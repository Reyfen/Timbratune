using System.Globalization;
using Microsoft.Extensions.DependencyInjection;
using Reyfen.Timbratune.App;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Features.LiveMonitor;
using Reyfen.Timbratune.Features.MetricCompare;
using Reyfen.Timbratune.Features.TakeDetails;
using Reyfen.Timbratune.Services;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Tests;

public sealed class CommunityWeightTests
{
    private static readonly MetricRegistry Registry = MetricRegistry.Default;
    private static readonly MetricInfo Metric = WeightModule.Perceived;

    private static Recording Community(double raw) =>
        new() { Id = 1, Weight = new Weight { H1a3cDb = raw, Estimator = CommunityWeight.Estimator } };

    [Theory]
    [InlineData(-20, -20.9686)]
    [InlineData(0, -14.7846)]
    [InlineData(50, .6754)]
    public void ConversionPreservesTheFullRange(double raw, double expected)
    {
        var take = Community(raw);
        Assert.Equal(expected, CommunityWeight.ToDb(raw), 12);
        Assert.Equal(expected, Metric.Take!(take)!.Value, 12);
        Assert.Null(take.Weight!.Score);
        Assert.Equal(raw, take.Weight.H1a3cDb);
        take.Weight.Estimator = null;
        Assert.Null(Metric.Take(take));
        Assert.Equal(raw, WeightModule.Weight.Take!(take));
    }

    [Theory]
    [InlineData(5.771668822768433, -13, "medium")]
    [InlineData(9.005821474773608, -12, "heavy")]
    public void ExactLimitsAgreeAcrossCardLiveAndLabel(double raw, double db, string zone)
    {
        var card = new StatCardViewModel(Metric, null, null!, "");
        card.Update(Community(raw));
        Assert.Equal(db, card.Value);
        Assert.Equal(zone, card.Zone!.Name);
        Assert.Equal(CommunityWeight.Guide, card.Sub);
        Assert.Equal(CommunityWeight.Guide, card.ToolTip);
        var lines = Registry.Metrics.Select(_ => (IReadOnlyList<TimedValue>)Array.Empty<TimedValue>()).ToArray();
        lines[Registry.Id(WeightModule.Weight).Index] = Enumerable.Range(0, 60).Select(i => new TimedValue(.4 + i * .01, raw)).ToArray();
        var quick = new LiveSnapshot(1, null, new LiveSeries(Registry, lines), false)
            { WeightReading = new(CommunityWeight.Estimator) };
        var label = new LiveWeightLabel();
        label.Update(quick);
        Assert.Equal(card.Zone, label.Current);
        var frame = LiveTimelinesViewModel.Compute(quick, [new(Registry.Id(Metric), Metric)]);
        Assert.All(frame.Lines.Single(), p => Assert.Equal(db, p.Value, 9));
    }

    [Fact]
    public void LiveLineAndLabelIgnoreFrameToFrameSwings()
    {
        // Frames swing 1.9 dB (after conversion) around a medium reading.
        var lines = Registry.Metrics.Select(_ => (IReadOnlyList<TimedValue>)Array.Empty<TimedValue>()).ToArray();
        var label = new LiveWeightLabel();
        for (int count = 201; count < 210; count++)
        {
            lines[Registry.Id(WeightModule.Weight).Index] = Enumerable.Range(0, count)
                .Select(i => new TimedValue(i * .01, 7.4 + (i % 3 - 1) * 3)).ToArray();
            var snapshot = new LiveSnapshot(count * .01, null, new LiveSeries(Registry, lines), false)
                { WeightReading = new(CommunityWeight.Estimator) };
            label.Update(snapshot);
            Assert.Equal("medium", label.Current!.Name);
            var frame = LiveTimelinesViewModel.Compute(snapshot, [new(Registry.Id(Metric), Metric)]);
            Assert.True(frame.IsCommunity);
            Assert.All(frame.Lines.Single(), p => Assert.Equal(CommunityWeight.ToDb(7.4), p.Value, .2));
        }
    }

    [Fact]
    public void SummaryAndTrendProjectSpectralDataOnce()
    {
        var detail = new RecordingDetail { Trends = new TakeTrends(), Speech = new SpeechSummary() };
        var source = new Quartiles(-5, 6, 14, 12);
        detail.Speech.Ranges["weight"] = source;
        detail.Speech.Ranges["perceived_weight"] = new(1, 2, 3, 5);
        foreach (var raw in new[] { -5, 6, 14 })
        {
            var slice = new TrendSlice(Registry.Count);
            slice.Values[Registry.Id(WeightModule.Weight).Index] = raw;
            detail.Trends.Points.Add(slice);
        }
        var take = Community(9);
        var view = new TakeViewModel(take, detail, false, null!, new BuildFeatureFlags(), Registry);
        var card = Assert.Single(view.StatCards, c => c.Title is "Vocal weight" or "Spectral tilt");
        Assert.Equal(Metric.Title, card.Title);
        Assert.Equal(CommunityWeight.ToDb(6), card.Value);
        var trend = view.PhraseTrends.Single(t => t.Title == Metric.Title);
        Assert.Equal(new Quartiles(CommunityWeight.ToDb(-5), CommunityWeight.ToDb(6), CommunityWeight.ToDb(14), 12), card.Range);
        Assert.Equal(card.Range, trend.Range);
        Assert.Equal(CommunityWeight.Caption, trend.Caption);
        Assert.Equal(new[] { card.Range!.P25, card.Range.P50, card.Range.P75 }, trend.Points.Select(p => p.Y!.Value));
        Assert.Same(source, detail.Speech.Ranges["weight"]);
        detail.Speech.MediansBySlice["weight"] = [5, null, 10];
        view.Update(take, detail);
        Assert.Equal(CommunityWeight.ToDb(5), trend.Points[0].Y);
        Assert.Null(trend.Points[1].Y);
    }

    [Fact]
    public void ComparisonExcludesOtherMethodBeforeScaling()
    {
        var community = Community(50);
        var official = new Recording { Id = 2, Weight = new Weight { Score = 1, Estimator = "official" } };
        using var player = new PlaybackService(new CompositionTests.NoPlayer());
        foreach (var active in new[] { community, official })
        {
            using var modal = new MetricModalViewModel(Metric, [community, official], [], active.Id,
                _ => null, _ => null, player, false, () => { });
            Assert.Equal($"take-{active.Id}", Assert.Single(modal.Takes).Key);
            Assert.Equal(DisplayScale.Weight.Include(Metric.Take!(active)), new DisplayScale(modal.Lo, modal.Hi));
            Assert.Contains("same weight method", modal.Blurb);
            Assert.Equal(active == community, modal.Blurb.StartsWith(CommunityWeight.Caption));
            Assert.Equal(active == official, modal.Blurb.Contains("How light or heavy the voice sounds"));
        }
    }

    [Fact]
    public void DecimalPointAndPrecisionAreStable()
    {
        var previous = CultureInfo.CurrentCulture;
        try
        {
            CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("pl-PL");
            var speech = new SpeechSummary();
            speech.Ranges["weight"] = new(0, 5.771668822768433, 9.005821474773608, 4);
            var card = new StatCardViewModel(Metric, null, null!, "");
            card.Update(Community(5), speech);
            Assert.Equal("-13.00", card.ValueText);
            Assert.Equal("-14.78 dB", card.Percentiles.Low);
            Assert.Equal("-12.00 dB", card.Percentiles.High);
            Assert.Equal("-13", PracticeMetrics.LimitNumber(WeightScale.MediumFrom));
            Assert.Equal("16.6", PracticeMetrics.LimitNumber(16.6));
            Assert.Equal("0.00", PracticeMetrics.CardNumber(-.001));
        }
        finally { CultureInfo.CurrentCulture = previous; }
    }

    [Fact]
    public async Task AppEngineMarksLiveAndSavedDataAndArchiveKeepsRawValues()
    {
        using var provider = new ServiceCollection().AddTimbratune().BuildServiceProvider();
        var engine = provider.GetRequiredService<IAnalysisEngine>();
        Assert.True(engine.HasPerceivedWeight);
        Assert.False(engine.HasSizeTrack);
        var path = RecordingManagerTests.ReplayPath;
        var result = await engine.AnalyzeAsync(path);
        var weight = result.Metrics.Weight!;
        Assert.Equal(CommunityWeight.Estimator, weight.Estimator);
        Assert.Null(weight.Score);
        Assert.NotNull(weight.H1a3cDb);
        using var archive = new MemoryStream();
        TakeArchive.Write(archive, result.Metrics, result.Detail, result.Series!, path);
        archive.Position = 0;
        var exported = TakeArchive.Read(archive);
        Assert.Equal(weight.H1a3cDb, exported.Metrics.Weight!.H1a3cDb);
        Assert.Equal(weight.Estimator, exported.Metrics.Weight.Estimator);
        Assert.Null(exported.Metrics.Weight.Score);
        Assert.Equal(Metric.Take!(result.Metrics), Metric.Take(exported.Metrics));

        using var file = File.OpenRead(path);
        var sound = Acoustics.WavDecoder.Decode(file);
        using var live = engine.StartLive((int)sound.SamplingFrequency);
        live.AppendCaptured(sound.ToMono().Select(v => (float)v).ToArray());
        var quick = live.Update(full: false);
        Assert.True(quick.WeightReading.IsCommunity);
        Assert.NotEmpty(quick.Series[quick.WeightReading.Source]);
        var final = live.Update(final: true);
        Assert.Equal(weight.Estimator, final.Result!.Metrics.Weight!.Estimator);
        Assert.Null(final.Result.Metrics.Weight.Score);
    }
}
