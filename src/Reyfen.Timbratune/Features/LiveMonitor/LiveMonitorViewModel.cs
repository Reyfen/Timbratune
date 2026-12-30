using System.Diagnostics;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using Microsoft.Extensions.DependencyInjection;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Storage.Settings;
using Reyfen.Timbratune.Diagnostics;
using Reyfen.Timbratune.Shared.State;

namespace Reyfen.Timbratune.Features.LiveMonitor;

/// <summary>
/// The live graphs while recording (and frozen on the final state while the take is analyzed).
/// Each snapshot is smoothed on the analysis thread, where <see cref="ILiveSession.SnapshotReady"/>
/// is raised (as the app always did, on the live worker); only the finished frame goes to the UI
/// thread. Also the choice of how much of the take the graphs show.
/// </summary>
public sealed partial class LiveMonitorViewModel : ObservableObject
{
    private readonly ILiveSession _session;
    private readonly ISettings _settings;
    private readonly IReadOnlyList<LiveLine> _lines;
    // Read on the analysis thread: a boxed double? is replaced, never changed, so reads are whole.
    private volatile object? _windowSeconds;
    private long _chartsApplied;
    private LiveChartHistory? _history;
    private Action<LiveSnapshot>? _onSnapshot;
    internal Action<Action> Post { get; init; } = work => Dispatcher.UIThread.Post(work);
    public volatile bool Reading;
    public event Action<Shared.MeterReading[]>? MetersReady;

    public LiveMonitorViewModel(ILiveSession session, ISettings settings, MetricRegistry registry, IAnalysisEngine engine)
    {
        _session = session;
        _settings = settings;
        _lines = LiveLine.ForDisplay(registry, engine.HasPerceivedWeight, engine.HasSizeTrack);
        LiveWindow = LiveMonitorSettings.OptionFor(settings.Get(LiveMonitorSettings.WindowSeconds));
        session.Started += (_, _) =>
        {
            var history = _history = new LiveChartHistory();
            Timelines = new LiveTimelinesViewModel(_lines);
            Timelines.Apply(LiveTimelinesViewModel.Compute(LiveSnapshot.Empty, _lines, Window));

            // Keep one pending frame per take. Even a worker finishing after
            // Ended cannot replace a newer take's frame or reuse its history.
            Action? pending = null;
            void QueueFrame(Action apply)
            {
                if (Interlocked.Exchange(ref pending, apply) != null) return;
                Post(() =>
                {
                    var latest = Interlocked.Exchange(ref pending, null);
                    if (_history == history) latest?.Invoke();
                });
            }

            _onSnapshot = snapshot => OnSnapshot(snapshot, history, QueueFrame);
            session.SnapshotReady += _onSnapshot;
        };
        session.Ended += (_, _) =>
        {
            session.SnapshotReady -= _onSnapshot;
            _onSnapshot = null;
            _history = null;
            Timelines = null;
        };
    }

    /// <summary>The graphs; null when nothing is live.</summary>
    [ObservableProperty] private LiveTimelinesViewModel? _timelines;

    /// <summary>How much of the take the live graphs show: all of it, or a sliding window of the last N s.</summary>
    [ObservableProperty] private LiveWindowOption _liveWindow = LiveWindowOption.All[0];

    public IReadOnlyList<LiveWindowOption> WindowOptions => LiveWindowOption.All;

    private double? Window => (double?)_windowSeconds;

    // Redraw straight away with the new window instead of waiting for the next audio.
    partial void OnLiveWindowChanged(LiveWindowOption value)
    {
        _windowSeconds = value?.Seconds;
        _settings.Set(LiveMonitorSettings.WindowSeconds, value?.Seconds ?? 0);
        // While recording the next update (≤ 100 ms) applies it: the snapshot's series lists are
        // refilled by the live analysis and are only read on its thread.
        if (_session.IsRecording) return;
        if (_history != null && _session.Latest is { } snapshot && Timelines is { } timelines)
            timelines.Apply(_history.Compute(snapshot, _lines, value?.Seconds), _session.WeightLabel);
    }

    // Analysis thread.
    private void OnSnapshot(LiveSnapshot snapshot, LiveChartHistory history, Action<Action> queueFrame)
    {
        LiveTimelinesViewModel.Frame frame;
        // Resizing can change which presentation is active during this update.
        var compact = Reading;
        using (Perf.Measure("live.compute")) frame = history.Compute(snapshot, _lines, compact ? 10 : Window);
        if (compact)
        {
            var meters = new Shared.MeterReading[4];
            meters[2] = Shared.MeterReading.From(frame.PitchLine, frame.Elapsed);
            for (int i = 0; i < _lines.Count; i++)
            {
                int index = _lines[i].Info.Name switch { "size" => 0, "perceived_weight" => 1, "pitch_sd" => 3, _ => -1 };
                if (index >= 0) meters[index] = Shared.MeterReading.From(frame.Lines[i], frame.Elapsed);
            }
            void ApplyMeters()
            {
                if (Timelines?.WeightChart is { IsWeight: true } chart)
                {
                    meters[1] = meters[1].WithWeightScale(chart.Scale);
                    chart.Scale = meters[1].Scale!.Value;
                }
                MetersReady?.Invoke(meters);
            }
            queueFrame(ApplyMeters);
            return;
        }
        var weightLabel = _session.WeightLabel;
        queueFrame(() => Apply(snapshot, frame, weightLabel));
    }

    private void Apply(LiveSnapshot snapshot, LiveTimelinesViewModel.Frame frame, Zone? weightLabel)
    {
        if (Timelines is not { } timelines) return; // ended meanwhile
        // Experiment (profiling builds): "slowcharts" moves the graphs at most every 200 ms.
        if (Perf.Flags.Contains("slowcharts") && !snapshot.IsFinal && Stopwatch.GetElapsedTime(_chartsApplied).TotalMilliseconds < 200) return;
        // "nocharts": the graphs don't move while recording (the analysis and their data still run), to
        // measure what drawing them costs.
        if (Perf.Flags.Contains("nocharts") && !snapshot.IsFinal) return;
        _chartsApplied = Stopwatch.GetTimestamp();
        using (Perf.Measure("live.apply")) timelines.Apply(frame, weightLabel);
    }
}

/// <summary>The live graphs' settings.</summary>
public static class LiveMonitorSettings
{
    /// <summary>How much of the take the live graphs show, in seconds; 0 = the whole take. Device-only for now (owner, 2026-10-15).</summary>
    public static readonly SettingKey<double> WindowSeconds =
        new("liveMonitor.windowSeconds", 0, SettingScope.Device, SettingsJson.Default.Double);

    /// <summary>The choice for a stored value; an unknown one (e.g. from a newer version) shows the whole take.</summary>
    public static LiveWindowOption OptionFor(double seconds) =>
        LiveWindowOption.All.FirstOrDefault(o => (o.Seconds ?? 0) == seconds) ?? LiveWindowOption.All[0];
}

// Use the very same moving contour as the recording screen, including revisions
// to the recent past and the seams between rolling engine segments.
internal sealed class LivePitchSession(ILiveAnalysis engine, int rate) : ILivePitchSession
{
    private readonly LiveChartHistory _history = new();

    private long _nextFull;
    public void Append(ReadOnlySpan<float> samples) => engine.AppendCaptured(samples);

    public PitchFrame Update()
    {
        // The recording screen also refreshes the full phrase boundaries once a second.
        bool full = engine.SampleCount >= _nextFull;
        if (full) _nextFull = (long)engine.SampleCount + rate;
        var frame = _history.Compute(engine.Update(full: full), [], 10);
        var line = frame.PitchLine;
        for (int i = line.Count - 1; i >= 0; i--)
        {
            if (!double.IsFinite(line[i].Value)) continue;
            // Keep the display clear during a pause, even if an old phrase is still on screen.
            if (frame.Elapsed - line[i].T > .3) break;
            return new PitchFrame(frame.Elapsed, line, line[i].Value);
        }
        return new PitchFrame(frame.Elapsed, line, null);
    }

    public void Dispose() => engine.Dispose();
}

public static class LiveMonitorFeature
{
    public static IServiceCollection AddLiveMonitorFeature(this IServiceCollection services)
    {
        services.AddSingleton<ISettingKey>(LiveMonitorSettings.WindowSeconds);
        services.AddSingleton<LiveMonitorViewModel>();
        services.AddSingleton<Func<int, ILivePitchSession>>(sp => rate =>
        {
            var engine = sp.GetRequiredService<IAnalysisEngine>();
            var live = engine is IPitchPreview preview ? preview.StartPitch(rate) : engine.StartLive(rate);
            return new LivePitchSession(live, rate);
        });
        return services;
    }
}
