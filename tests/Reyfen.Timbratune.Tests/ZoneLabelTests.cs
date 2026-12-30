using Reyfen.Timbratune.Controls;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Analysis.Metrics.Resonance;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Features.TakeDetails;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Tests;

public sealed class ZoneLabelTests
{
    // A 320-wide phone has 10-unit dashboard insets and 19 per side on the card.
    // The formant gauges sit inside another card with 15 per side.
    private const int PhoneBar = 320 - 2 * (10 + 19);
    private const int GaugeBar = PhoneBar - 2 * 15;

    private static ZoneLabels.Label[] Layout(IReadOnlyList<Zone> zones, DisplayScale scale,
        double width, double labelWidth = 24)
    {
        var labels = ZoneLabels.Place(zones, scale, width, _ => labelWidth);
        double right = -1;
        foreach (var label in labels)
        {
            Assert.True(label.Left > right);
            Assert.True(label.Width > 0);
            right = label.Left + label.Width;
            Assert.InRange(right, 0, width + 1e-9);
        }
        Assert.Equal(zones.Skip(1).Select(z => z.From).Where(x => x > scale.Lo && x < scale.Hi),
            labels.Select(l => l.Value).Where(x => x != scale.Lo && x != scale.Hi));
        return labels;
    }

    private static double Center(ZoneLabels.Label label) => label.Left + label.Width / 2;

    [Theory]
    [InlineData(90)]
    [InlineData(144)]
    [InlineData(240)]
    public void TimelineKeepsEveryLimitAndOnlyMovesCrowdedCenters(double height)
    {
        foreach (var zones in new[] { Zones.Pitch, Zones.Size, Zones.PitchSd, Zones.F2, Zones.F3,
                     Zones.Loudness, Zones.Hnr, Zones.Jitter, Zones.Melody, Zones.PerceivedWeight })
        {
            var labels = TimelineChart.AxisLabels(zones, zones[0].From, zones[^1].To, height).ToArray();
            foreach (var zone in zones.Skip(1)) Assert.Contains(labels, l => l.Value == zone.From);
            Assert.All(labels, l => Assert.InRange(l.Y, 0, height));
            for (int i = 1; i < labels.Length; i++)
                Assert.True(labels[i - 1].Y - labels[i].Y >= 12 - 1e-9);
        }

        foreach (var scale in new[] { DisplayScale.Weight, new DisplayScale(-20, -6) })
        {
            var labels = TimelineChart.AxisLabels(Zones.PerceivedWeight, scale.Lo, scale.Hi, height).ToArray();
            Assert.Equal(new[] { scale.Lo, -13, -12, scale.Hi }, labels.Select(l => l.Value));
            Assert.Equal(height, labels[0].Y);
            Assert.Equal(0, labels[^1].Y);
            Assert.Equal(Math.Max(12, height / (scale.Hi - scale.Lo)), labels[1].Y - labels[2].Y, 9);
            Assert.Equal(height * (1 - scale.Position(-12.5)), (labels[1].Y + labels[2].Y) / 2, 9);
        }
    }

    [Fact]
    public void TimelineDropsOnlyTheCrowdedEnd()
    {
        var labels = TimelineChart.AxisLabels(Zones.PitchSd, 0, 80, 90).ToArray();
        Assert.Equal(new double[] { 6, 15, 80 }, labels.Select(l => l.Value));
        Assert.Equal(12, labels[0].Y - labels[1].Y, 9);
        Assert.Equal(90 * (1 - 10.5 / 80), (labels[0].Y + labels[1].Y) / 2, 9);
    }

    [Fact]
    public void WideBarsCenterEveryTransitionAndKeepBothEnds()
    {
        foreach (var zones in new[] { Zones.Pitch, Zones.Size, Zones.PerceivedWeight, Zones.F2, Zones.F3 })
        {
            var labels = Layout(zones, new(zones[0].From, zones[^1].To), 900);
            Assert.Equal(zones.Count + 1, labels.Length);
            Assert.Equal(0, labels[0].Left);
            Assert.Equal(900, labels[^1].Left + labels[^1].Width);
            for (int i = 1; i < zones.Count; i++)
                Assert.Equal(900 * (zones[i].From - zones[0].From) / (zones[^1].To - zones[0].From), Center(labels[i]), 9);
        }
    }

    [Theory]
    [InlineData(PhoneBar)]
    [InlineData(GaugeBar)]
    [InlineData(340 - 38)]
    public void WidenedWeightSplitsTheMinimumMovementEqually(int width)
    {
        var scale = DisplayScale.Weight.IncludeRange(new(-19.1, -13, -6.4, 8));
        Assert.Equal(new DisplayScale(-20, -6), scale);
        var labels = Layout(Zones.PerceivedWeight, scale, width, 20);
        Assert.Equal(new double[] { -20, -13, -12, -6 }, labels.Select(l => l.Value));
        Assert.Equal(24, Center(labels[2]) - Center(labels[1]), 9);
        Assert.Equal(width * 15d / 14, Center(labels[1]) + Center(labels[2]), 9);
    }

    [Fact]
    public void PhoneBarsKeepEvenTheClosestLimits()
    {
        Layout(Zones.PerceivedWeight, DisplayScale.Weight, PhoneBar, 19);
        Layout(Zones.Pitch, new(75, 260), PhoneBar);
        Layout(Zones.Size, new(13, 21), PhoneBar, 25);
        Layout(Zones.F2, new(1100, 2000), GaugeBar, 30);
        Layout(Zones.F3, new(2100, 3400), GaugeBar, 30);
        var widened = Layout(Zones.Pitch, new DisplayScale(75, 260).IncludeRange(new(60.2, 150, 339.6, 8)), 560);
        Assert.Equal(170, Center(widened[1]), 9);
        Assert.Equal(210, Center(widened[2]), 9);
    }

    [Fact]
    public void AConflictingEndGivesWayBeforeASingleLimitMoves()
    {
        Zone[] two = [new(0, 9, ZoneColorKey.Fem, ""), new(9, 100, ZoneColorKey.Masc, "")];
        var labels = Layout(two, new(0, 100), 200);
        Assert.Equal(new double[] { 9, 100 }, labels.Select(l => l.Value));
        Assert.Equal(18, Center(labels[0]));
        labels = Layout(two, new(-90, 10), 200);
        Assert.Equal(new double[] { -90, 9 }, labels.Select(l => l.Value));
        Assert.Equal(200, labels[^1].Left + labels[^1].Width);
    }

    [Fact]
    public void FourZonesPackAsAGroupAndIgnoreOutsideLimits()
    {
        Zone[] four = [new(0, 48, ZoneColorKey.Fem, ""), new(48, 50, ZoneColorKey.Neutral, ""),
            new(50, 52, ZoneColorKey.Grow, ""), new(52, 100, ZoneColorKey.Masc, "")];
        var labels = Layout(four, new(0, 100), 200);
        Assert.Equal(new double[] { 72, 100, 128 }, labels[1..^1].Select(Center));
        Assert.Equal(3, Layout(four, new(0, 100), 50).Length);
        Assert.Equal(new double[] { 49, 50, 52, 55 }, Layout(four, new(49, 55), 240).Select(l => l.Value));
        Assert.Equal(new double[] { 48, 50, 52 }, Layout(four, new(48, 52), 240).Select(l => l.Value));
    }

    [Fact]
    public void WeightUsesConvertedNegativeValuesAndClearsShortRanges()
    {
        var card = new StatCardViewModel(WeightModule.Perceived, default(MetricId), null!, "Compare");
        var speech = new SpeechSummary();
        var take = new Recording { Weight = new Weight { Score = 4 } };
        card.Update(take);
        Assert.False(card.Percentiles.HasRange);
        speech.Ranges["perceived_weight"] = new(3, 4, 5, 4);
        card.Update(take, speech);
        Assert.Equal("-12.83", card.ValueText);
        Assert.Equal("-14.92 dB", card.Percentiles.Low);
        Assert.Equal("-10.74 dB", card.Percentiles.High);
        Assert.Contains("25th percentile", card.Percentiles.Description);
        Assert.Contains("75th percentile", card.Percentiles.Description);
        Assert.Equal("Compare", card.ToolTip);
        speech.Ranges["perceived_weight"] = new(3, 4, 5, 3);
        card.Update(take, speech);
        Assert.False(card.Percentiles.HasRange);
        Assert.Null(card.Percentiles.Description);
    }

    [Fact]
    public void FormantsUseTheSamePrecisionAndNoDanglingSeparators()
    {
        var gauge = new GaugeViewModel("F2", "", ResonanceModule.F2, default, null!, "Compare");
        var speech = new SpeechSummary();
        speech.Ranges["f2"] = new(1340.126, 1410.678, 1510.789, 8);
        gauge.Update(new Recording(), speech);
        Assert.Equal("1410.68", gauge.ValueText);
        Assert.Equal("Hz", gauge.Unit);
        Assert.Equal("1340.13 Hz", gauge.Percentiles.Low);
        Assert.Equal("1510.79 Hz", gauge.Percentiles.High);
        Assert.Equal("Compare", gauge.ToolTip);
        gauge.Update(new Recording());
        Assert.Equal("—", gauge.ValueText);
        Assert.False(gauge.Percentiles.HasRange);
    }
}
