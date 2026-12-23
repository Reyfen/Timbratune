using Reyfen.Timbratune.Acoustics.Numerics;
using Reyfen.Timbratune.Core.Analysis.Tracks;
using Reyfen.Timbratune.Core.Models;
using static Reyfen.Timbratune.Core.Analysis.AnalysisPostProcessor;
using WeightSection = Reyfen.Timbratune.Core.Models.Weight;

namespace Reyfen.Timbratune.Core.Analysis.Metrics.Weight;

/// <summary>
/// Vocal weight: spectral_weight() of analyze.py — the Iseli–Alwan corrected H1*–A3* (and the raw
/// H1–A3) averaged over ≤ 250 voiced frames, plus the LTAS tilt; the corrected value per phrase
/// and per trend slice; and the weight series on every measurable voiced frame.
/// </summary>
public sealed class WeightModule : IMetricModule
{
    public string Name => "weight";

    public TrackSet RequiredTracks => TrackSet.WeightFrames | TrackSet.Ltas;

    public static readonly MetricInfo Weight = new()
    {
        Name = "weight", Title = "Weight (spectral)", Unit = "dB", Zones = Domain.Zones.Weight, Lo = 0, Hi = 20,
        Take = r => r.Weight?.H1a3cDb,
        Columns = MetricColumns.Trend | MetricColumns.Phrase, ColumnKey = "weight_db",
        Card = new(_ => "source spectral tilt (corrected H1*–A3*) — the _thickness_ of the voice itself (separate from " +
                        "pitch & resonance) · lighter leans feminine. **Heads up:** weight is hard to pin to a gender " +
                        "across people (lots of overlap), so it's most useful as **your own change over time**, not a " +
                        "vs-others verdict."),
        Compare = new(v => v.Weight.H1a3cDb, Gendered: true,
            "source spectral tilt (corrected H1*–A3*) · lighter leans feminine — but weight doesn't gender-separate reliably, so watch your OWN change over time"),
        Trend = new("spectral tilt · lower = lighter / more feminine", "Chart5") { MeasuredSinceVersion = 1 },
        Live = new("median over about 2 s", LiveSmoothing.Vowel),
    };

    public static readonly MetricInfo Perceived = new()
    {
        Name = "perceived_weight", Title = "Vocal weight", Unit = "dB", Lo = 1, Hi = 7,
        Zones = Domain.Zones.PerceivedWeight, Take = r => r.Weight?.Score,
        Columns = MetricColumns.Trend,
        Card = new(r => r.Weight?.Status switch
        {
            "unavailable" => "Weight analysis unavailable. Your audio and other measurements are safe.",
            "short" => "Speak for at least 2 seconds to see a reading.",
            "quiet" => "No clear voiced speech in this sample.",
            "sections" => "Average across long sections · 1 light to 7 heavy",
            "live" => "Up to 2 seconds · 1 light to 7 heavy",
            _ when r.DurationS < 10 => "Short preview · try 10 seconds or more",
            "windows" => "Median of voiced readings · 1 light to 7 heavy",
            _ => "Whole take · 1 light to 7 heavy · 0.4.0.9"
        }),
        Compare = new(_ => null, Gendered: false, "Compare takes scored with the same model. Lower scores sound lighter."),
        Trend = new("weight estimates · lower is lighter", "Chart5"),
        Live = new("1 light to 7 heavy · recent points can settle", LiveSmoothing.Vowel),
        Chip = new("weight dB"),
    };

    private static readonly IReadOnlyList<MetricInfo> All = MetricInfo.Numbered(Weight, Perceived);

    public IReadOnlyList<MetricInfo> Metrics => All;

    public void Measure(in TrackView tracks, RawAnalysisBuilder raw)
    {
        var derived = tracks.Derived;
        if (derived.Tracks.Has(TrackSet.WeightFrames)) raw.WeightFrames = derived.WeightFrames;
        else
        {
            var voiced = derived.Tracks.Has(TrackSet.VoicedFrames) ? derived.Voiced : RawAnalysisAssembler.VoicedFrames(tracks.Pitch);
            raw.WeightFrames = RawAnalysisAssembler.WeightFrames(voiced, tracks.WeightRow);
        }
        raw.Ltas = tracks.Ltas ?? [];
    }

    public void Summarize(MetricContext context) =>
        context.Metrics.Weight = SpectralWeight(context.Raw.WeightFrames, context.Raw.Ltas, context.Raw.Get("sampling_frequency"));

    /// <summary>The corrected H1*–A3* per weight frame (time, dB).</summary>
    public object? DetailData(RawAnalysis raw)
    {
        var fs = raw.Get("sampling_frequency");
        return raw.WeightFrames.Select(w => (w.T, CorrectedH1A3(w, fs))).Where(p => double.IsFinite(p.Item2)).ToList();
    }

    public void FillPhrase(DetailInputs inputs, object? data, Phrase phrase, MetricValues columns)
    {
        if (data is not IReadOnlyList<(double T, double H1A3c)> frames) return;
        var weight = frames.Where(w => phrase.Start <= w.T && w.T <= phrase.End).Select(w => w.H1A3c).ToList();
        columns[Weight] = weight.Count > 0 ? Clean(weight.Average()) : null;
    }

    public void FillTrend(DetailInputs inputs, object? data, in TrendWindow window, MetricValues columns)
    {
        if (data is not IReadOnlyList<(double T, double H1A3c)> frames) return;
        var w = window;
        var weight = frames.Where(x => w.Contains(x.T)).Select(x => x.H1A3c).ToList();
        columns[Weight] = weight.Count > 0 ? Clean(weight.Average()) : null;
    }

    public void BuildSeries(in TrackView t, SeriesLines lines)
    {
        var b = lines.Buffers;
        // The voiced frames from the track stages when they made them (live), else derived here.
        var derived = t.Derived;
        var voiced = derived.Tracks.Has(TrackSet.VoicedFrames) ? derived.Voiced : RawAnalysisAssembler.VoicedFrames(t.Pitch, b.Voiced);
        var weightRow = t.WeightRow;
        if (b.Rows.Length < voiced.Count) b.Rows = new RawAnalysis.WeightRow?[Math.Max(voiced.Count, 2 * b.Rows.Length)];
        var rows = b.Rows;
        // Rows are memoised live, so only frames not yet measured cost anything.
        Parallel.For(0, voiced.Count, Parallelism.Options, k => rows[k] = weightRow(voiced[k].T, voiced[k].F0));
        var weight = lines[Weight];
        weight.Clear();
        for (var k = 0; k < voiced.Count; k++)
        {
            if (rows[k] is not { } w) continue;
            var value = CorrectedH1A3(w, t.SamplingFrequency);
            if (double.IsFinite(value)) weight.Add(new(w.T, value));
        }
    }

    public void WriteSeries(in TrackView tracks, SeriesLines lines, IDictionary<string, FrameSeries> series) =>
        series[TakeSeries.Weight] = FrameSeriesBuilder.Series(lines[Weight], "dB", tracks.Pitch.Grid.Step, 2,
            "corrected H1*-A3* on measurable voiced pitch frames");

    // ------------------------------------------------------------------
    // spectral_weight(): Iseli–Alwan corrected H1*–A3*, plus LTAS tilt
    // ------------------------------------------------------------------
    internal static WeightSection SpectralWeight(
        IReadOnlyList<RawAnalysis.WeightRow> frames,
        IReadOnlyList<(double X, double Y)> ltas,
        double fs)
    {
        var corrected = new List<double>();
        var raw = new List<double>();
        foreach (var w in frames)
        {
            var h1a3c = CorrectedH1A3(w, fs);
            var h1a3 = w.H1 - w.A3;
            if (double.IsFinite(h1a3c)) corrected.Add(h1a3c);
            if (double.IsFinite(h1a3)) raw.Add(h1a3);
        }

        double? tilt = null;
        var pts = ltas.Where(p => double.IsFinite(p.Y)).ToList();
        if (pts.Count >= 4) tilt = LinearSlope(pts) * 1000.0;

        return new WeightSection
        {
            H1a3cDb = Clean(corrected.Count > 0 ? corrected.Average() : null),
            H1a3Db = Clean(raw.Count > 0 ? raw.Average() : null),
            TiltDbKhz = Clean(tilt),
        };
    }

    /// <summary>H1* − A3* for one frame: both harmonics formant-corrected against F1–F3.</summary>
    internal static double CorrectedH1A3(RawAnalysis.WeightRow w, double fs)
    {
        var h1Corr = w.H1;
        var a3Corr = w.A3;
        foreach (var (fn, bn) in new[] { (w.F1, w.B1), (w.F2, w.B2), (w.F3, w.B3) })
        {
            h1Corr -= IseliCorrection(w.F0, fn, bn, fs);
            a3Corr -= IseliCorrection(w.K3 * w.F0, fn, bn, fs);
        }
        return h1Corr - a3Corr;
    }

    /// <summary>
    /// Iseli–Alwan (2007) vocal-tract correction for one formant, in dB — the
    /// boost a pole pair at <paramref name="fFormant"/> (bandwidth
    /// <paramref name="bwFormant"/>) adds at <paramref name="fHarmonic"/>.
    /// </summary>
    internal static double IseliCorrection(double fHarmonic, double fFormant, double bwFormant, double fs)
    {
        var r = Math.Exp(-Math.PI * bwFormant / fs);
        var omega = 2 * Math.PI * fFormant / fs;
        var omegaH = 2 * Math.PI * fHarmonic / fs;
        var num = Math.Pow(r * r - 2 * r * Math.Cos(omega) + 1, 2);
        var den = (r * r - 2 * r * Math.Cos(omega + omegaH) + 1)
                  * (r * r - 2 * r * Math.Cos(omega - omegaH) + 1);
        if (den <= 0 || num <= 0) return 0.0;
        return 10.0 * Math.Log10(num / den);
    }
}
