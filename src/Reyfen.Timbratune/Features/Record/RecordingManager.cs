using System.Diagnostics;
using CommunityToolkit.Mvvm.Messaging;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Core.Diagnostics;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Core.Platform;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Diagnostics;
using Reyfen.Timbratune.Shared;
using Reyfen.Timbratune.Shared.Messaging;
using Reyfen.Timbratune.Shared.Platform;
using Reyfen.Timbratune.Shared.State;
using Reyfen.Timbratune.Shared.Telemetry;

namespace Reyfen.Timbratune.Features.Record;

/// <summary>
/// Recording a take: the microphone, the live analysis that follows it, and Stop: the WAV is
/// trimmed by &lt; 10 ms so its pitch frames line up with the live ones, then analyzed in full
/// and saved. It is the <see cref="ILiveSession"/> the live views follow.
/// </summary>
public sealed class RecordingManager : ILiveSession
{
    /// <summary>
    /// One update starts at most this often, on the analysis thread. 200 ms saved no CPU on a
    /// Pixel 4a (the analysis' work is per frame of audio, and the lines glide all the time
    /// either way) and made the dots staler (HANDOFF §8u).
    /// </summary>
    private static readonly TimeSpan Tick = TimeSpan.FromMilliseconds(100);

    /// <summary>How often a full update (whole-take statistics, for the live take's cards) runs.</summary>
    private static readonly TimeSpan FullInterval = TimeSpan.FromSeconds(1);

    private readonly IAudioRecorder _recorder;

    /// <summary>The recorder's microphone choice; null when it can't choose (the fake-mic replay).</summary>
    public IInputDeviceSelection? InputDevices => _recorder as IInputDeviceSelection;
    private readonly IAnalysisEngine _engine;
    private readonly RecordingStore _store;
    private readonly IDeviceInfo? _device;
    private readonly IAnalysisScheduler _scheduler;
    private readonly IPermissions _permissions;
    private readonly ITakeCatalog _catalog;
    private readonly IActiveTakeService _active;
    private readonly IMessenger _messenger;
    private readonly IAnalytics _analytics;
    private readonly ICrashReporter _crashes;
    private readonly IAppLog _log;
    private ILiveAnalysis? _live;
    private Task _loop = Task.CompletedTask;
    private CancellationTokenSource? _loopStop;
    private int? _savedId;
    private string? _capture;
    public bool CanRecover => _store.PendingCapture() != null;
    // Leave room to finalize an ordinary RIFF header before the 4 GiB limit.
    public bool NeedsStop => _recorder.CaptureFailure != null ||
        _live?.SampleCount >= int.MaxValue - 5L * _recorder.SampleRate;

    public RecordingManager(IAudioRecorder recorder, IAnalysisEngine engine, RecordingStore store, IAnalysisScheduler scheduler,
        IPermissions permissions, ITakeCatalog catalog, IActiveTakeService active, IMessenger messenger,
        IAnalytics? analytics = null, ICrashReporter? crashes = null, IAppLog? log = null, IDeviceInfo? device = null)
    {
        _device = device;
        _analytics = analytics ?? NullAnalytics.Instance;
        _crashes = crashes ?? NullCrashReporter.Instance;
        _log = log ?? NullAppLog.Instance;
        _recorder = recorder;
        _engine = engine;
        _store = store;
        _scheduler = scheduler;
        _permissions = permissions;
        _catalog = catalog;
        _active = active;
        _messenger = messenger;
    }

    /// <summary>Shown under the panel when the analysis engine can't run (recording still works).</summary>
    public string? EngineWarning => _engine.IsAvailable ? null : "⚠️ " + _engine.UnavailableReason;

    // Read on the analysis thread.
    private volatile bool _isRecording;

    public bool IsLive { get; private set; }
    public bool IsRecording { get => _isRecording; private set => _isRecording = value; }
    private LiveWeightLabel _weightLabel = new();
    public Zone? WeightLabel => _weightLabel.Current;
    public LiveSnapshot? Latest { get; private set; }

    public event Action<LiveSnapshot>? SnapshotReady;
    public event EventHandler? Started;
    public event EventHandler? Ended;

    /// <summary>Starts recording (UI thread); false when the microphone isn't allowed. Throws if it can't open.</summary>
    public async Task<bool> StartAsync(ReadingSnapshot? reading = null)
    {
        if (!await _permissions.RequestMicrophoneAsync()) return false;
        _live = _engine.StartLive(_recorder.SampleRate);
        _recorder.SamplesCaptured += OnSamplesCaptured;
        _capture = reading == null ? _store.BeginCapture() : await Task.Run(() => _store.BeginCapture(reading));
        _recorder.Start(_capture);
        _log.Log(AppLogLevel.Info, "recording", $"started at {_recorder.SampleRate} Hz");
        Latest = null;
        _weightLabel = new();
        IsLive = IsRecording = true;
        Started?.Invoke(this, EventArgs.Empty);
        _messenger.Send(new RecordingStarted());
        _loopStop = new CancellationTokenSource();
        _loop = RunLiveAsync(_live, _loopStop.Token);
        return true;
    }

    // Audio thread: copy the block into the live signal (quantized exactly as the WAV stores it).
    private void OnSamplesCaptured(ReadOnlySpan<float> samples) => _live?.AppendCaptured(samples);

    /// <summary>
    /// The live updates. They run on the scheduler's live thread (one low-priority thread with its
    /// loops limited to a few cores on the native heads), starting at most once per 100 ms tick, so
    /// the UI and the renderer always have CPU left: running them back to back on every core made a
    /// Pixel 9 drop frames while recording (51 → 54.6 fps, frames over 50 ms 21 → 9 per 30 s).
    /// After a slow update the next one waits for the next tick, as with the UI timer this replaced.
    /// The whole-take statistics are only computed about once a second (the live take's cards).
    /// </summary>
    private async Task RunLiveAsync(ILiveAnalysis live, CancellationToken stop)
    {
        var period = Stopwatch.Frequency * Tick.Ticks / TimeSpan.TicksPerSecond;
        var nextTick = Stopwatch.GetTimestamp() + period;
        long lastFull = 0, lastStart = 0;
        var hadResult = false;
        try
        {
            while (!stop.IsCancellationRequested)
            {
                // The next tick still ahead: after a slow update that is the next one, not straight away.
                var now = Stopwatch.GetTimestamp();
                while (nextTick <= now) nextTick += period;
                await Task.Delay(Stopwatch.GetElapsedTime(now, nextTick), stop).ConfigureAwait(false);
                now = Stopwatch.GetTimestamp();
                // Experiment (profiling builds): "liveslow" updates at most every 500 ms.
                if (Perf.Flags.Contains("liveslow") && lastStart != 0 && Stopwatch.GetElapsedTime(lastStart).TotalMilliseconds < 500) continue;
                lastStart = now;
                var full = !hadResult || Stopwatch.GetElapsedTime(lastFull) >= FullInterval;
                if (full) lastFull = now;
                try
                {
                    var hasResult = await _scheduler.RunLiveAsync(() =>
                    {
                        LiveSnapshot snapshot;
                        using (Perf.Measure(full ? "live.update" : "live.update-quick")) snapshot = live.Update(full: full);
                        if (IsRecording) Publish(snapshot);
                        return snapshot.Result is not null;
                    }).ConfigureAwait(false);
                    hadResult |= hasResult;
                }
                catch (Exception e)
                {
                    // A failed live update only skips one refresh; the saved analysis is unaffected.
                    _log.Log(AppLogLevel.Warning, "recording", e, "a live update failed");
                    if (_crashes.IsEnabled) _crashes.Report(e, "recording.live");
                }
            }
        }
        catch (OperationCanceledException)
        {
        }
    }

    // Analysis thread (or, for the final snapshot, a pool thread): the handlers do their work here.
    private void Publish(LiveSnapshot snapshot)
    {
        _weightLabel.Update(snapshot);
        Latest = snapshot;
        SnapshotReady?.Invoke(snapshot);
    }

    /// <summary>
    /// Stops recording and saves the take: the final live update on the trimmed audio, the full
    /// analysis of the file, then the take is stored (UI thread). The live views stay on the final
    /// state until <see cref="FinishAsync"/>.
    /// </summary>
    /// <param name="progress">How far it has got, 0–1 (the last live update, the analysis, saving).</param>
    public async Task<Recording> StopAsync(string label, IProgress<double> progress)
    {
        // Shares of the time after Stop, measured on a 27.6 s take: the last live update, the analysis, saving.
        const double liveShare = 0.15, analysisShare = 0.80;
        var stopStart = Stopwatch.GetTimestamp();
        IsRecording = false;
        _loopStop?.Cancel();
        string? wav = null;
        try
        {
            wav = await _recorder.StopAsync(); // after this no more samples arrive
            _recorder.SamplesCaptured -= OnSamplesCaptured;
            if (wav != _capture)
            {
                // Older adapters can return a finished temporary file.
                File.Move(wav, _capture!);
                wav = _capture!;
            }
            await _loop; // an update still running finishes first

            // Trim the take so its pitch frames sit exactly on the live ones, then freeze the
            // live view on the final live state while the saved analysis runs.
            if (_live is { } live)
            {
                var recorded = (int)((new FileInfo(wav).Length - 44) / 2);
                // Never shorten the playable file to a stale analysis cursor.
                var length = recorded == live.SampleCount ? live.AlignedLength(recorded) : recorded;
                WavWriter.Truncate(wav, length);
                var finalStart = Stopwatch.GetTimestamp();
                await _scheduler.RunSavedAsync(() =>
                {
                    var snapshot = live.Update(final: true, length: Math.Min(length, live.SampleCount));
                    Publish(snapshot);
                    return snapshot;
                });
                Perf.Report("stop.final-live", Stopwatch.GetElapsedTime(finalStart).TotalMilliseconds);
            }
            progress.Report(liveShare);

            var analyzeStart = Stopwatch.GetTimestamp();
            using var recording = _live;
            var savedEngine = _engine.WithRecording(recording);
            // Capture and the final live update have both finished. Only the small
            // score history is needed while decoding the WAV and rebuilding tracks.
            _live = null;
            _loop = Task.CompletedTask;
            var result = await savedEngine.AnalyzeAsync(wav, progress: new Progress(f => progress.Report(liveShare + analysisShare * f)));
            progress.Report(liveShare + analysisShare);
            return await StoreAsync(wav, label, result, progress, stopStart, analyzeStart);
        }
        catch (Exception e)
        {
            _log.Log(AppLogLevel.Error, "recording", e, "Stop failed");
            if (_crashes.IsEnabled) _crashes.Report(e, "recording.stop");
            throw;
        }
    }

    public async Task<Recording> RecoverAsync(string label, IProgress<double> progress)
    {
        if (IsLive) throw new InvalidOperationException("Stop recording before recovery.");
        var wav = _store.PendingCapture() ?? throw new FileNotFoundException("No unfinished take found.");
        var start = Stopwatch.GetTimestamp();
        progress.Report(0);
        await Task.Run(() => _store.RepairCapture(wav));
        var result = await _engine.AnalyzeAsync(wav, progress: progress);
        return await StoreAsync(wav, wav == _capture ? label : "recovered take", result, progress, start, start);
    }

    private async Task<Recording> StoreAsync(string wav, string label, AnalysisResult result,
        IProgress<double> progress, long stopStart, long analysisStart)
    {
        var analysisMs = Stopwatch.GetElapsedTime(analysisStart).TotalMilliseconds;
        var entry = result.Metrics;
        entry.Label = string.IsNullOrWhiteSpace(label) ? "untitled take" : label.Trim();
        entry.Note = "";
        var recorded = File.GetCreationTime(wav);
        entry.Date = recorded.ToString("yyyy-MM-dd");
        entry.RecordedAt = Recording.Timestamp(recorded);
        entry.SourceFile = Path.GetFileName(wav);
        entry.RecordedOn = _device?.Describe();
        Recording saved;
        using (Perf.Measure("stop.save"))
            saved = await Task.Run(() => _store.CommitCapture(wav, entry, result.Detail, result.Series));
        progress.Report(1);
        _savedId = saved.Id;
        var stopSeconds = Stopwatch.GetElapsedTime(stopStart).TotalSeconds;
        _log.Log(AppLogLevel.Info, "recording", $"saved a {saved.DurationS ?? 0:0.0} s take: analysis {analysisMs:0} ms, Stop to saved {stopSeconds:0.00} s");
        if (_analytics.IsEnabled) _analytics.TakeAnalyzed(new(TakeSource.Recorded, saved, stopSeconds));
        return saved;
    }

    /// <summary>After a saved take: shows it, announces it, and ends the live views (UI thread).</summary>
    public async Task FinishAsync()
    {
        _active.SelectLatest();
        await _catalog.ReloadAsync();
        if (_savedId is { } id) _messenger.Send(new TakeSaved(id));
        _savedId = null;
        End();
    }

    /// <summary>Abandons the recording after a failure (UI thread): the microphone is released and the live views end.</summary>
    public void Cancel()
    {
        IsRecording = false;
        _loopStop?.Cancel();
        _recorder.SamplesCaptured -= OnSamplesCaptured;
        _recorder.Cancel();
        End();
    }

    private void End()
    {
        _live?.Dispose();
        _live = null;
        Latest = null;
        if (!IsLive) return;
        IsLive = false;
        Ended?.Invoke(this, EventArgs.Empty);
    }

    /// <summary>Progress forwarded as it comes (on the analysis' threads), without capturing a context.</summary>
    private sealed class Progress(Action<double> report) : IProgress<double>
    {
        public void Report(double value) => report(value);
    }
}
