using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Storage.Settings;
using Reyfen.Timbratune.Features.LiveMonitor;
using Reyfen.Timbratune.Shared;
using Reyfen.Timbratune.Shared.State;

namespace Reyfen.Timbratune.Tests;

public sealed class LiveMonitorTests
{
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void LateFrameCannotWidenTheNextTake(bool reading)
    {
        var session = new Session();
        var posts = new Queue<Action>();
        var monitor = new LiveMonitorViewModel(session, new Settings(), MetricRegistry.Default, new Engine())
            { Reading = reading, Post = posts.Enqueue };
        int meterUpdates = 0;
        monitor.MetersReady += _ => meterUpdates++;

        session.Start();
        var finishOldUpdate = session.CaptureUpdate(1);
        session.End();
        session.Start();
        var chart = monitor.Timelines!.WeightChart!;
        finishOldUpdate();
        while (posts.TryDequeue(out var old)) old();
        Assert.Equal(DisplayScale.Weight, chart.Scale);
        Assert.Equal(0, meterUpdates);

        // A late worker must also leave the current take's pending update intact.
        session.CaptureUpdate(4)();
        session.CaptureUpdate(7)();
        finishOldUpdate();
        while (posts.TryDequeue(out var work)) work();
        Assert.Equal(new DisplayScale(-16, -6), chart.Scale);
        Assert.Equal(reading ? 1 : 0, meterUpdates);
    }

    private sealed class Session : ILiveSession
    {
        public bool IsLive { get; private set; }
        public bool IsRecording => IsLive;
        public LiveSnapshot? Latest => null;
        public Zone? WeightLabel => null;
        public event Action<LiveSnapshot>? SnapshotReady;
        public event EventHandler? Started;
        public event EventHandler? Ended;

        public void Start() { IsLive = true; Started?.Invoke(this, EventArgs.Empty); }
        public void End() { IsLive = false; Ended?.Invoke(this, EventArgs.Empty); }

        public Action CaptureUpdate(double score)
        {
            var registry = MetricRegistry.Default;
            var lines = registry.Metrics.Select(_ => (IReadOnlyList<TimedValue>)Array.Empty<TimedValue>()).ToArray();
            lines[registry.Id(WeightModule.Perceived).Index] = [new(1, score)];
            var snapshot = new LiveSnapshot(1, null, new LiveSeries(registry, lines), false);
            var handler = SnapshotReady!;
            return () => handler(snapshot);
        }
    }

    private sealed class Settings : ISettings
    {
        public event Action<ISettingKey>? Changed;
        public T Get<T>(SettingKey<T> key) => key.Default;
        public void Set<T>(SettingKey<T> key, T value) => Changed?.Invoke(key);
    }

    private sealed class Engine : IAnalysisEngine
    {
        public bool HasPerceivedWeight => true;
        public bool IsAvailable => true;
        public string? UnavailableReason => null;
        public Task<AnalysisResult> AnalyzeAsync(string wavPath, double registerFloorHz,
            CancellationToken cancellationToken, IProgress<double>? progress) => throw new NotSupportedException();
    }
}
