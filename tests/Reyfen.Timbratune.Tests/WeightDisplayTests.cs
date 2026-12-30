using System.Globalization;
using CommunityToolkit.Mvvm.Input;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Features.LiveMonitor;
using Reyfen.Timbratune.Features.MetricCompare;
using Reyfen.Timbratune.Features.TakeActions;
using Reyfen.Timbratune.Features.TakeDetails;
using Reyfen.Timbratune.Features.TakeLibrary;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Tests;

public sealed class WeightDisplayTests
{
    private static MetricInfo Metric => WeightModule.Perceived;
    private static readonly MetricRegistry Registry = MetricRegistry.Default;

    private static TakeViewModel View(Recording take, RecordingDetail detail) =>
        new(take, detail, false, new RelayCommand<MetricId>(_ => { }), new BuildFeatureFlags(), Registry);

    [Theory]
    [InlineData(-13, 3.9177892725383945, 1)]
    [InlineData(-12, 4.395738805569991, 2)]
    public void WeightBoundariesUseUnroundedDb(double boundary, double score, int zone)
    {
        Assert.Equal(boundary, WeightScale.ToDb(score));
        string[] names = ["light", "medium", "heavy"];
        ZoneColorKey[] colors = [ZoneColorKey.Fem, ZoneColorKey.Neutral, ZoneColorKey.Masc];
        foreach (var db in new[] { Math.BitDecrement(boundary), boundary, Math.BitIncrement(boundary) })
        {
            int expected = db < boundary ? zone - 1 : zone;
            Assert.Equal(expected, PracticeMetrics.Zone(1, db));
            Assert.Equal(names[expected], Zones.ZoneOf(Metric.Zones!, db)!.Name);
            var live = LiveTimelinesViewModel.CurrentValue([new(1, db)], "dB", Metric.Zones!, 1, false, true);
            Assert.Equal(colors[expected], live.Zone);
            Assert.Equal(Zones.Fmt(boundary), Zones.Fmt(db));
        }

        var card = new StatCardViewModel(Metric, null, null!, "");
        foreach (var raw in new[] { score - .0001, score, score + .0001 })
        {
            var take = new Recording { Weight = new Weight { Score = raw } };
            card.Update(take);
            var chip = TakeCardViewModel.ChipFor(Metric, take);
            Assert.Equal(new TakeChip(card.ValueText, $"weight dB · {card.Zone!.Name}"), chip);
            Assert.Equal(names[raw < score ? zone - 1 : zone], card.Zone!.Name);
            Assert.Equal(boundary.ToString("F2", CultureInfo.InvariantCulture), card.ValueText);
        }
    }

    [Fact]
    public void GuideUsesAxisMinusEvenWithATypographicMinus()
    {
        var original = CultureInfo.CurrentCulture;
        var culture = (CultureInfo)original.Clone();
        culture.NumberFormat.NegativeSign = "\u2212";
        try
        {
            CultureInfo.CurrentCulture = culture;
            Assert.Equal("\u221213", WeightScale.MediumFrom.ToString());
            Assert.Equal("Light below -13 dB \u00b7 Medium from -13 to below -12 dB \u00b7 Heavy at -12 dB and above",
                WeightScale.Guide);
        }
        finally { CultureInfo.CurrentCulture = original; }
    }

    [Fact]
    public void CardAndReadIncludePartialQuartilesAndMarker()
    {
        var card = new StatCardViewModel(Metric, null, null!, "");
        Assert.Equal((-16d, -7d), (card.Lo, card.Hi));
        var take = new Recording { Weight = new Weight { Score = 4 } };
        var speech = new SpeechSummary();
        speech.Ranges[Metric.Name] = new Quartiles(2, 4, 5, 10);
        card.Update(take, speech);
        Assert.Equal((-18d, -7d), (card.Lo, card.Hi));
        Assert.Equal(WeightScale.ToDb(2), card.Range!.P25);
        Assert.Equal(WeightScale.ToDb(4), card.Value);
        take.Weight.Score = 7;
        card.Update(take);
        Assert.Equal((-18d, -6d), (card.Lo, card.Hi));
        Assert.Equal("-6.55", card.ValueText);

        var reading = new MeterReading(WeightScale.ToDb(7), WeightScale.ToDb(2), WeightScale.ToDb(5))
            .WithWeightScale(PracticeMetrics.Scale(1));
        var scale = reading.Scale!.Value;
        Assert.Equal(new DisplayScale(-18, -6), scale);
        foreach (var value in new[] { reading.Q1!.Value, -13, -12, reading.Q3!.Value, reading.Current!.Value })
            Assert.Equal((value + 18) / 12, scale.Position(value), 12);
        Assert.Equal(scale, default(MeterReading).WithWeightScale(scale).Scale);
    }

    [Fact]
    public void LiveScaleOnlyGrowsUntilNextTake()
    {
        var line = new LiveLine(Registry.Id(Metric), Metric);
        var graph = new LiveTimelinesViewModel([line]);
        var chart = graph.WeightChart!;
        void Frame(double t, double score) =>
            graph.Apply(new(t, t - 1, 1, null, [], [[new(t, WeightScale.ToDb(score))]]));
        Assert.Equal((-16d, -7d), (chart.Lo, chart.Hi));
        Frame(1, 1);
        Assert.Equal((-20d, -7d), (chart.Lo, chart.Hi));
        Frame(2, 7);
        Assert.Equal((-20d, -6d), (chart.Lo, chart.Hi));
        Assert.Equal("-6.55 dB", chart.ValueText);
        Frame(3, double.NaN);
        Frame(4, 4);
        Assert.Equal((-20d, -6d), (chart.Lo, chart.Hi));
        Assert.Equal(DisplayScale.Weight, new LiveTimelinesViewModel([line]).WeightChart!.Scale);
    }

    [Fact]
    public void TrendAndComparisonExtendColorsToBothEnds()
    {
        var detail = new RecordingDetail { Trends = new TakeTrends(), Speech = new SpeechSummary() };
        foreach (var score in new[] { 1, 3.9177, 4 })
        {
            var slice = new TrendSlice(Registry.Metrics.Count);
            slice.Values[Registry.Id(Metric).Index] = score;
            detail.Trends.Points.Add(slice);
        }
        detail.Speech.Ranges[Metric.Name] = new Quartiles(3, 4, 7, 10);
        var view = View(new Recording { Weight = new Weight { Score = 4 } }, detail);
        var trend = view.PhraseTrends.Single(t => t.Title == Metric.Title);
        Assert.Equal(WeightScale.ToDb(3.9177), trend.Points[1].Y);
        Assert.Equal(WeightScale.ToDb(7), trend.Range!.P75);
        var comparison = MetricModalViewModel.ScaleFor(Metric, [WeightScale.ToDb(1), WeightScale.ToDb(7)]);
        Assert.Equal(DisplayScale.Weight, MetricModalViewModel.ScaleFor(Metric, [WeightScale.ToDb(4)]));
        Assert.Equal(new DisplayScale(-20, -6), comparison);
        Assert.Equal(comparison.WeightBands(), trend.Bands);
        Assert.Equal((-20d, -13d, -12d, -6d),
            (trend.Bands![0].From, trend.Bands[0].To, trend.Bands[1].To, trend.Bands[2].To));
    }

    [Theory]
    [InlineData("0.3.2", null, 0)]
    [InlineData("0.4.0", 1.125, 6)]
    public void ArchiveKeepsMeasurementAndOriginalIdAfterReload(string version, double? score, int original)
    {
        var folder = Directory.CreateTempSubdirectory("take-import-");
        try
        {
            var paths = new DataPaths(folder.FullName);
            var store = new RecordingStore(paths);
            var wav = Path.Combine(folder.FullName, "source.wav");
            File.WriteAllBytes(wav, new byte[128]);
            var source = new Recording { Id = original, Weight = new Weight { H1a3cDb = 8.25, Score = score } };
            using var archive = new MemoryStream();
            TakeArchive.Write(archive, source, new RecordingDetail(), new TakeSeries(), wav, version);
            for (int i = 0; i < 2; i++)
            {
                archive.Position = 0;
                var copy = Path.Combine(folder.FullName, "copy.wav");
                var export = TakeArchive.Extract(archive, copy);
                Assert.Equal(version, export.AppVersion);
                store.AddImported(export, copy);
            }
            var loaded = new RecordingStore(paths).Load();
            Assert.Equal(2, loaded.Count);
            Assert.NotEqual(loaded[0].Heading, loaded[1].Heading);
            foreach (var take in loaded)
            {
                Assert.Equal(original, take.ImportedTakeId);
                Assert.Equal(score, take.Weight!.Score);
                Assert.Equal(8.25, take.Weight.H1a3cDb);
                var view = View(take, store.LoadDetail(take)!);
                var expected = score.HasValue ? "Vocal weight" : "Spectral tilt";
                var card = Assert.Single(view.StatCards, c => c.Title is "Vocal weight" or "Spectral tilt");
                Assert.Equal(expected, card.Title);
                if (score == null) Assert.Null(TakeCardViewModel.ChipFor(Metric, take));
                var manager = new TakeActionsManager(store, null!, null!, null!, null!, null!);
                var dialog = new TakeDialogViewModel(take, TakeDialogKind.Delete, manager, _ => { });
                Assert.Contains(take.DisplayId, dialog.ConfirmText);
                Assert.Equal(WeightScale.Estimate(score) ?? 8.25, card.Value);
                Assert.Equal(original == 0 ? $"#{take.Id} · imported take" : $"#{take.Id} · from take-6", take.DisplayId);
                Assert.Equal(original == 0 ? "imported-take.tmbr" : "take-6.tmbr", TakeActionsManager.BatchName(take, true));
                using var again = new MemoryStream();
                TakeArchive.Write(again, take, store.LoadDetail(take)!, store.LoadSeries(take)!, wav);
                again.Position = 0;
                var result = TakeArchive.Read(again);
                Assert.Equal(original, result.Take.Id);
                Assert.Equal(original, result.Metrics.Id);
                Assert.Equal(score, result.Metrics.Weight!.Score);
            }
        }
        finally { folder.Delete(true); }
    }
}
