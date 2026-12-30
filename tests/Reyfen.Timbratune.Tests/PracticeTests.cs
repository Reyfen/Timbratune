using Reyfen.Timbratune.Services;
using System.Globalization;
using Reyfen.Timbratune.Controls;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Features.TakeDetails;
using Reyfen.Timbratune.Features.LiveMonitor;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Features.PitchMatch;
using Reyfen.Timbratune.Features.Read;
using Reyfen.Timbratune.Features.TakeActions;
using Reyfen.Timbratune.Features.TakeLibrary;
using Reyfen.Timbratune.Shared;
using static Reyfen.Timbratune.Features.PitchMatch.PitchMatchViewModel;

namespace Reyfen.Timbratune.Tests;

public sealed class PracticeTests
{
    [Fact]
    public void MeterUsesLastRevisionInEachAudioBinAndExpiresSpeech()
    {
        TimedValue[] points =
        [
            new(0, -50), new(10, 1), new(10.2, 2), new(10.3, double.NaN),
            new(10.4, 3), new(10.6, 9), new(10.61, 4), new(10.62, double.PositiveInfinity)
        ];
        Assert.Equal(new MeterReading(4, 1.75, 3.25), MeterReading.From(points, 11));
        Assert.Equal(new MeterReading(null, 1.75, 3.25), MeterReading.From(points, 20));
        Assert.Equal(default, MeterReading.From(points, 20.1));
        Assert.Equal(new MeterReading(2, null, null), MeterReading.From(points, 10.25));
        Assert.Equal(new MeterReading(3, 3, 3), MeterReading.From(
            [new(0,3), new(.1,3), new(.2,3), new(.3,3)], .3));
    }

    [Fact]
    public void ConfirmationAndNavigationShareOneFadeBoundary()
    {
        var before = SaveFrame.At(1299);
        Assert.False(before.ShowDot);
        Assert.Equal(1, before.Circle);
        var start = SaveFrame.At(1300);
        Assert.True(start.ShowDot);
        Assert.Equal(1, start.Circle);
        Assert.Equal(0, start.Highlight);
        var next = SaveFrame.At(1301);
        Assert.True(next.Circle < 1 && next.Highlight > 0 && next.Dot > 0);
        Assert.Equal(0, SaveFrame.At(1680).Circle);
        Assert.Equal(new SaveFrame(1,0,0,1,0,true), SaveFrame.At(3300));
        Assert.Equal(SaveFrame.At(3300), SaveFrame.At(0, true));
    }

    [Theory]
    [InlineData(559.9, false)]
    [InlineData(560, true)]
    [InlineData(762, true)]
    public void CompactRecordingRowUsesAvailableWidth(double width, bool inline) =>
        Assert.Equal(inline, Features.Record.RecordPanelView.FitsSingleRow(width));

    [Fact]
    public void CardLocationsAndWidthsIncludeTheOnePointDividers()
    {
        var (lines, starts) = MeasurementGrid.GeometryFor(405);
        Assert.Equal(new double[] {114,202,290}, lines);
        Assert.Equal(new double[] {33,127,214,303}, starts);
        Assert.Equal(1, TakeCardsView.ColumnsFor(402, false));
        Assert.Equal(2, TakeCardsView.ColumnsFor(1006, false));
        Assert.Equal(3, TakeCardsView.ColumnsFor(1006, true));
        Assert.Equal(3, TakeCardsView.ColumnsFor(1260, false));
    }

    [Theory]
    [InlineData(0,16.6,17.4)]
    [InlineData(1,-13,-12)]
    [InlineData(2,145,165)]
    [InlineData(3,6,15)]
    public void CategoryUsesRawMeasurements(int metric, double start, double end)
    {
        Assert.Equal(0, PracticeMetrics.Zone(metric, Math.BitDecrement(start)));
        Assert.Equal(1, PracticeMetrics.Zone(metric, start));
        Assert.Equal(2, PracticeMetrics.Zone(metric, end));
        Assert.Equal(0, PracticeMetrics.Scale(metric).Position(-50));
        Assert.Equal(1, PracticeMetrics.Scale(metric).Position(450));
    }

    [Fact]
    public void ReadingsPreferSpeechAndDoNotSubstituteSpectralWeight()
    {
        var take = new Recording { Weight = new Weight { H1a3cDb = 12 } };
        var speech = new SpeechSummary();
        var weight = WeightModule.Perceived;
        var movement = new MetricInfo { Name="pitch_sd", Title="Variability", Unit="Hz", Take=_=>20 };
        Assert.Null(PracticeMetrics.Reported(weight,take,speech));
        Assert.Null(PracticeMetrics.Reported(movement,take,speech));
        Assert.Equal(20,PracticeMetrics.Reported(movement,take,null));
        take.Weight.Score=3.9;
        Assert.Equal(WeightScale.ToDb(3.9),PracticeMetrics.Reported(weight,take,speech));
        speech.Ranges["perceived_weight"]=new Quartiles(2,3,4,50);
        Assert.Equal(WeightScale.ToDb(3),PracticeMetrics.Reported(weight,take,speech));
    }

    [Fact]
    public void WeightCardAndTrendUseOneDbScaleWithoutRewritingArchives()
    {
        var metric = WeightModule.Perceived;
        var card = new StatCardViewModel(metric, null, null!, "");
        var take = new Recording { Weight = new Weight { Score = 4, H1a3cDb = -1.25, Status = "windows" } };
        var speech = new SpeechSummary();
        var raw = new Quartiles(2, 3, 4, 50);
        speech.Ranges["perceived_weight"] = raw;
        card.Update(take, speech);
        Assert.Equal("dB", card.Unit);
        Assert.Equal(-14.92026398, card.Value!.Value, 7);
        Assert.Equal(-12.82799287, metric.Take!(take)!.Value, 7);
        Assert.Equal(card.Value, PracticeMetrics.DisplayPoint(metric, 3));
        Assert.Equal(new Quartiles(WeightScale.ToDb(2), WeightScale.ToDb(3), WeightScale.ToDb(4), 50), card.Range);
        Assert.DoesNotContain("1 light", card.Sub);
        Assert.DoesNotContain("Spectral tilt", card.Sub);
        Assert.Same(raw, speech.Ranges["perceived_weight"]);
        Assert.Equal(4, take.Weight.Score);
        Assert.Equal(-1.25, WeightModule.Weight.Take!(take));
        Assert.Equal(-1.25, PracticeMetrics.DisplayPoint(WeightModule.Weight, -1.25));
        Assert.Null(WeightModule.Weight.Zones);
        card.Update(take);
        Assert.Equal(metric.Take(take), card.Value);
        Assert.Null(card.Range);
    }

    [Fact]
    public void LiveAndReadUseTheSameWeightUnitsAndKeepGapsAndRevisions()
    {
        var source = new[] { new TimedValue(1, 2), new TimedValue(2, double.NaN), new TimedValue(3, 5) };
        var registry = MetricRegistry.Default;
        var id = registry.Id(WeightModule.Perceived);
        var series = new IReadOnlyList<TimedValue>[id.Index + 1];
        series[id.Index] = source;
        var snapshot = new LiveSnapshot(3, null, new LiveSeries(registry, series), false);
        IReadOnlyList<TimedValue> Compute() =>
            LiveTimelinesViewModel.Compute(snapshot, [new LiveLine(id, WeightModule.Perceived)]).Lines.Single();
        var line = Compute();
        Assert.Equal(new TimedValue(1, WeightScale.ToDb(2)), line[0]);
        Assert.True(double.IsNaN(line[1].Value));
        Assert.Equal(2, source[0].Value);
        Assert.Equal(WeightScale.ToDb(5), MeterReading.From(line, 3).Current);
        var latest = LiveTimelinesViewModel.CurrentValue(line, "dB", Zones.PerceivedWeight, 3, false, true);
        Assert.Equal("-10.74 dB", latest.Text);
        Assert.Equal(ZoneColorKey.Masc, latest.Zone);
        source[0] = new TimedValue(1, 3.5);
        Assert.Equal(WeightScale.ToDb(3.5), Compute()[0].Value);
        Assert.Equal(WeightScale.ToDb(2), line[0].Value);
    }

    [Fact]
    public void WeightConversionPreservesUnroundedZonesAndRelativeDistances()
    {
        Assert.Null(WeightScale.Estimate(null));
        Assert.Null(WeightScale.Estimate(double.NaN));
        Assert.Null(WeightScale.Estimate(0));
        Assert.Null(WeightScale.Estimate(8));
        for (int i = 100; i <= 700; i++)
        {
            double score = i / 100d;
            double db = WeightScale.ToDb(score);
            var scale = PracticeMetrics.Scale(1).Include(db);
            var low = Math.Min(-16, Math.Floor(db));
            var high = Math.Max(-7, Math.Ceiling(db));
            Assert.Equal((db - low) / (high - low), scale.Position(db), 12);
            Assert.Equal(db < -13 ? 0 : db < -12 ? 1 : 2, PracticeMetrics.Zone(1, db));
        }
    }

    [Fact]
    public void MeasurementTextIsFiniteAndLocalized()
    {
        Assert.Equal(156.46.ToString(CultureInfo.CurrentCulture)+" Hz", Zones.Fmt(156.456789, " Hz"));
        Assert.Equal("0", Zones.Fmt(-.0001));
        Assert.Equal("—", Zones.Fmt(double.NaN));
        Assert.Equal("—", Zones.Fmt(null));
        Assert.Equal("—", Zones.Fmt(double.PositiveInfinity));
    }

    [Theory]
    [InlineData(0, 82, 330)]
    [InlineData(1, 147, 349)]
    [InlineData(2, 73, 175)]
    [InlineData(3, 131, 523)]
    [InlineData(4, 58, 233)]
    public void PitchScalePadsEveryKeyboardWithTwoEqualSemitones(int index, int low, int high)
    {
        var scale = Layouts[index];
        Assert.Equal(low, (int)Math.Round(scale.FloorHz));
        Assert.Equal(high, (int)Math.Round(scale.CeilingHz));
        Assert.Equal(0d, scale.Position(Hertz(scale.High + 2)), 12);
        Assert.Equal(1d, scale.Position(Hertz(scale.Low - 2)), 12);
        var distance = 1d / (scale.High - scale.Low + 4);
        for (int i = scale.Low - 2; i < scale.High + 2; i++)
            Assert.Equal(distance, scale.Position(Hertz(i)) - scale.Position(Hertz(i+1)), 12);
        Assert.Equal(2 * distance / 3, scale.TargetFraction, 12);
    }

    [Theory]
    [InlineData(.02, 140, 147, true)]
    [InlineData(.02, 140, 280, false)]
    [InlineData(.02, 270, 135, false)]
    [InlineData(.12, 210, 210, false)]
    [InlineData(0, 100, 110, false)]
    [InlineData(1e-12, 100, 110, false)]
    public void PitchMatchLeavesBreaksAtPausesAndOctaveSlips(double dt, double from, double to, bool expected) =>
        Assert.Equal(expected, PitchTrace.CanConnect(dt, from, to));

    [Fact]
    public void ReadingSurvivesRecoveryRenameAndArchiveRoundTrip()
    {
        var folder = Directory.CreateTempSubdirectory("timbratune-reading-");
        try
        {
            var paths = new DataPaths(folder.FullName);
            var store = new RecordingStore(paths);
            var reading = new ReadingSnapshot("🌈 A passage", "Line one…\n\n風と雨。");
            string capture = store.BeginCapture(reading);
            // The archive stores audio verbatim. No microphone or decoder is needed here.
            File.WriteAllBytes(capture, new byte[128]);
            var resumed = new RecordingStore(paths);
            var saved = resumed.CommitCapture(resumed.PendingCapture()!, new Recording(), new RecordingDetail(), new TakeSeries());
            Assert.Equal(reading.Title, saved.Label);
            resumed.Rename(saved, "First try");
            var renamed = Assert.Single(new RecordingStore(paths).Load());
            Assert.Equal("First try", renamed.Label);
            Assert.Equal(reading, renamed.Reading);
            using var archive = new MemoryStream();
            TakeArchive.Write(archive, renamed, new RecordingDetail(), new TakeSeries(), Path.Combine(resumed.FolderOf(renamed), RecordingStore.AudioName));
            archive.Position = 0;
            string temp = Path.Combine(folder.FullName, "copy.wav");
            var export = TakeArchive.Extract(archive, temp);
            Assert.Equal(reading, export.Take.Reading);
            Assert.Null(export.Metrics.Reading);
            var imported = store.AddImported(export, temp);
            Assert.NotEqual(saved.Id, imported.Id);
            var reloaded = new RecordingStore(paths).Load().Single(t => t.Id == imported.Id);
            Assert.Equal(saved.Id, reloaded.ImportedTakeId);
            Assert.Equal($"#{imported.Id} · from take-{saved.Id} · First try", reloaded.Heading);
            Assert.NotEqual(saved.Heading, reloaded.Heading);
            Assert.StartsWith($"take-{saved.Id}-", TakeActionsManager.BatchName(reloaded, true));
            var again = TakeArchive.Describe(reloaded, new RecordingDetail(), (string?)null, false);
            Assert.Equal(saved.Id, again.Take.Id);
            Assert.Equal(saved.Id, again.Metrics.Id);
            Assert.Null(again.Take.ImportedTakeId);
            Assert.Null(again.Take.SourceFile);
            Assert.Equal(reading, store.Load().Single(t => t.Id == imported.Id).Reading);
            Assert.Null(TakeArchive.Describe(new Recording(), new RecordingDetail(), (string?)null, false).Take.Reading);
        }
        finally { folder.Delete(true); }
    }

    [Fact]
    public void ImportedNamesUseProvenanceRatherThanRenamingTheRecording()
    {
        var take = new Recording { Id = 15, Label = "My voice", ImportedTakeId = 6 };
        Assert.Equal("#15 · from take-6 · My voice", take.Heading);
        Assert.Equal("take-6-My-voice.tmbr", TakeActionsManager.BatchName(take, true));
        take.ImportedTakeId = null;
        take.ImportedAudio = true;
        Assert.Equal("#15 · imported My voice", take.Heading);
        take.ImportedAudio = false;
        Assert.Equal("#15 · My voice", take.Heading);
        Assert.Equal(" dB", PracticeMetrics.Suffix(1));
        Assert.Equal(" Hz", PracticeMetrics.Suffix(2));
    }

    [Fact]
    public void PitchPadCoordinatesAndColorsAreAbsolute()
    {
        Assert.Equal(new[] {21,12,12,21,21}, Layouts.Select(p => 3*p.Columns));
        Assert.Equal(new[] {42,52,40,50,36}, Layouts.Select(p => p.Low));
        foreach (var layout in Layouts)
        {
            var keys = from r in new[]{2,1,0} from c in Enumerable.Range(0,layout.Columns) select layout.Midi(r,c);
            Assert.Equal(Enumerable.Range(layout.Low,layout.High-layout.Low+1), keys);
        }
        Assert.Equal("E2–D♯3", Layouts[2].Ends);
        Assert.Equal("G3", Note(Nearest(196)));
        Assert.Equal(196,Hertz(55),0);
        Assert.Equal(0,Cents(220,Hertz(57)));
        Assert.Equal(1200,Cents(440,Hertz(57)));
        Assert.Equal(-1200,Cents(110,Hertz(57)));
        Assert.Equal(new[]{"PracticeOutside","ZoneMasc","ZoneMasc","ZoneNeutral","ZoneNeutral",
            "ZoneFem","ZoneFem","PracticeOutside"},new[]{40,41,49,50,52,53,61,62}.Select(Zone));
    }

    [Fact]
    public void ExportNamesUseIdsEvenWhenTheLabelsMatch()
    {
        var take = new Recording { Id=2, Label="../one/two" };
        Assert.Equal("take-2-one-two.wav", TakeActionsManager.BatchName(take,false));
        take.Id=5;
        Assert.Equal("take-5-one-two.tmbr", TakeActionsManager.BatchName(take,true));
    }

    [Fact]
    public async Task TextsSurviveRestartAndMalformedFilesArePreserved()
    {
        var folder = Directory.CreateTempSubdirectory("timbratune-passages-");
        try
        {
            var store = new FileSystemDataStore(folder.FullName);
            var reader = new ReadingManager(new PassageStore(store));
            Assert.Equal(7, ReadViewModel.Sizes.Length);
            Assert.Empty((await reader.LoadAsync()).Personal);
            var passage = new Passage("one","Été","First paragraph…\n\n風と雨。");
            string id = ReadingManager.Presets.First().Id;
            await reader.SaveAsync(new Book([passage], [id], passage.Id));
            var book = await new ReadingManager(new PassageStore(store)).LoadAsync();
            Assert.Equal(passage, Assert.Single(book.Personal));
            Assert.Equal(id, Assert.Single(book.Hidden));
            Assert.Equal(passage.Id, book.Active);
            store.Write("reading/passages.json", s => s.Write("{"u8));
            await Assert.ThrowsAsync<System.Text.Json.JsonException>(reader.LoadAsync);
            using var stream = store.OpenRead("reading/passages.json");
            Assert.Equal(1, stream.Length);
        }
        finally { folder.Delete(true); }
    }
}
