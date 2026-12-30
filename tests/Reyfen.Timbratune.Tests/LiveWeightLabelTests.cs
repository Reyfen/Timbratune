using CommunityToolkit.Mvvm.Input;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Features.LiveMonitor;
using Reyfen.Timbratune.Features.TakeDetails;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Tests;

public sealed class LiveWeightLabelTests
{
    private static readonly MetricRegistry Registry = MetricRegistry.Default;
    private static readonly MetricInfo WeightMetric = WeightModule.Perceived;

    [Theory]
    [InlineData(-13, 0)]
    [InlineData(-12, 1)]
    public void EqualityGoesUpAndDownRequiresStrictlyBelow(double limit, int lowerIndex)
    {
        var lower = Zones.PerceivedWeight[lowerIndex];
        var higher = Zones.PerceivedWeight[lowerIndex + 1];
        Assert.Same(higher, LiveWeightLabel.Next(null, limit));
        Assert.Same(lower, LiveWeightLabel.Next(lower, limit));
        Assert.Same(lower, LiveWeightLabel.Next(lower, Math.BitDecrement(limit + .15)));
        Assert.Same(higher, LiveWeightLabel.Next(lower, limit + .15));
        Assert.Same(higher, LiveWeightLabel.Next(higher, limit - .15));
        Assert.Same(lower, LiveWeightLabel.Next(higher, Math.BitDecrement(limit - .15)));
    }

    [Fact]
    public void NoWaitForTwoZoneJumps()
    {
        var zones = Zones.PerceivedWeight;
        Assert.Same(zones[2], LiveWeightLabel.Next(zones[0], -11.85));
        Assert.Same(zones[0], LiveWeightLabel.Next(zones[2], -13.16));
        Assert.Same(zones[1], LiveWeightLabel.Next(zones[2], -13.15));
        Assert.Same(zones[1], LiveWeightLabel.Next(zones[0], -11.86));
    }

    private static LiveSnapshot Frame(double score)
    {
        var lines = new IReadOnlyList<TimedValue>[Registry.Metrics.Count];
        lines[Registry.Id(WeightMetric).Index] = [new(1, score)];
        return new(1, null, new LiveSeries(Registry, lines), false);
    }

    [Fact]
    public void MissingInvalidStaleOrFailedReadingsAndNewSessionsResetToRaw()
    {
        var near = Frame(3.95); // just above -13 dB
        foreach (var gap in new[] { LiveSnapshot.Empty, Frame(double.NaN), Frame(0),
                     near with { Elapsed = 2 }, near with { WeightUnavailable = true } })
        {
            var label = new LiveWeightLabel();
            label.Update(Frame(3));
            label.Update(near);
            Assert.Equal("light", label.Current!.Name);
            var fresh = new LiveWeightLabel();
            fresh.Update(near);
            Assert.Equal("medium", fresh.Current!.Name);
            label.Update(gap);
            Assert.Null(label.Current);
            label.Update(near);
            Assert.Equal("medium", label.Current!.Name);
        }
    }

    [Fact]
    public void LiveCardAndTimelineShareOnlyTheLabelAndNeverChangeTheReading()
    {
        var state = new LiveWeightLabel();
        state.Update(Frame(3));
        var snapshot = Frame(3.95);
        state.Update(snapshot);
        var take = new Recording { Weight = new Weight { Score = 3.95 } };
        var command = new RelayCommand<MetricId>(_ => { });
        var live = new TakeViewModel(take, null, true, command, new BuildFeatureFlags(), Registry, 1, state.Current);
        var saved = new TakeViewModel(take, null, true, command, new BuildFeatureFlags(), Registry);
        var card = live.StatCards.Single(c => c.Title == WeightMetric.Title);
        var raw = saved.StatCards.Single(c => c.Title == WeightMetric.Title);
        Assert.Equal("light", card.Zone!.Name);
        Assert.Equal("medium", raw.Zone!.Name);
        Assert.Equal(raw.ValueText, card.ValueText);
        Assert.Equal(WeightScale.ToDb(3.95), card.Value);
        Assert.Equal(3.95, take.Weight.Score);

        LiveLine[] lines = [new(Registry.Id(WeightMetric), WeightMetric)];
        var timeline = new LiveTimelinesViewModel(lines);
        var frame = LiveTimelinesViewModel.Compute(snapshot, lines);
        timeline.Apply(frame, state.Current);
        var chart = timeline.WeightChart!;
        Assert.Equal(card.Zone.Color, chart.ValueZone);
        Assert.Equal(card.Value, chart.Line.Single().Value);
        Assert.Equal("-12.93 dB", chart.ValueText);
        Assert.Equal(3.95, snapshot.Series[WeightMetric].Single().Value);

        // A gap can change only the label, even if the two displayed numbers are identical.
        state.Update(LiveSnapshot.Empty);
        state.Update(snapshot);
        live.Update(take, null, 2, state.Current);
        timeline.Apply(frame, state.Current);
        Assert.Equal(raw.Zone, card.Zone);
        Assert.Equal(raw.Zone.Color, chart.ValueZone);
        Assert.Equal(raw.Value, card.Value);
    }
}
