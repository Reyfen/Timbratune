using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Shared;

/// <summary>One view's axis in display units. Only the ends move, never the data or thresholds.</summary>
public readonly record struct DisplayScale(double Lo, double Hi)
{
    public static DisplayScale Weight => new(WeightScale.DefaultLow, WeightScale.DefaultHigh);

    public DisplayScale Include(double? value) => value is not double v || !double.IsFinite(v) ? this
        : v < Lo ? this with { Lo = Math.Floor(v) }
        : v > Hi ? this with { Hi = Math.Ceiling(v) } : this;

    public DisplayScale IncludeRange(Quartiles? range) =>
        Include(range?.P25).Include(range?.P75);

    public double Position(double value) => Math.Clamp((value - Lo) / (Hi - Lo), 0, 1);

    public IReadOnlyList<Zone> WeightBands()
    {
        var bands = Zones.PerceivedWeight;
        if (this == Weight) return bands;
        return [bands[0] with { From = Lo }, bands[1], bands[2] with { To = Hi }];
    }
}

/// <summary>Raw thresholds are shared with Analysis. Only displayed positions are clamped.</summary>
public static class PracticeMetrics
{
    // Speech summaries and time series remain in their original archive units.
    // MetricInfo.Take already returns display units, so never project a fallback twice.
    public static double? DisplayPoint(MetricInfo info, double? raw, WeightReading weight = default) =>
        info.Name == "perceived_weight" ? weight.Estimate(raw) : raw;

    public static Quartiles? DisplayRange(MetricInfo info, SpeechSummary? speech, Recording recording)
    {
        if (info.Name != "perceived_weight") return speech?.Ranges.GetValueOrDefault(info.Name);
        var weight = WeightReading.Of(recording);
        return weight.Range(speech?.Ranges.GetValueOrDefault(weight.Source.Name));
    }

    public static double? Reported(MetricInfo metric, Recording recording, SpeechSummary? speech)
    {
        var weight = WeightReading.Of(recording);
        var source = metric.Name == "perceived_weight" ? weight.Source : metric;
        var median = DisplayPoint(metric, speech?.Ranges.GetValueOrDefault(source.Name)?.P50, weight);
        var value = median ?? (speech != null && metric.Name is "pitch_sd" or "loudness" ? null : metric.Take?.Invoke(recording));
        return value is double x && double.IsFinite(x) ? x : null;
    }

    /// <summary>A zone limit under a bar: the same decimal point as the readings, no trailing zeros.</summary>
    public static string LimitNumber(double value) => value.ToString("0.##", System.Globalization.CultureInfo.InvariantCulture);

    // Reserve the same two decimal places for every reading, including whole Hz.
    public static string CardNumber(double? value) => value is double v && double.IsFinite(v)
        ? (Math.Abs(v) < .005 ? 0 : Math.Round(v, 2)).ToString("F2", System.Globalization.CultureInfo.InvariantCulture)
        : "—";

    public static readonly string[] Names = ["Size", "Weight", "Pitch", "Variability"];
    public static string Suffix(int index) => Units[index].Length == 0 ? "" : " " + Units[index];
    public static readonly string[] Units = ["cm", "dB", "Hz", "Hz"];
    private static readonly IReadOnlyList<Zone>[] Scales = [Zones.Size, Zones.PerceivedWeight, Zones.Pitch, Zones.PitchSd];
    public static readonly double[] Low = Scales.Select(s => s[0].From).ToArray();
    // Read's compact variability rail ends at 40 Hz, while the full SD scale extends to 80.
    public static readonly double[] High = [Zones.Size[^1].To, Zones.PerceivedWeight[^1].To, Zones.Pitch[^1].To, 40];
    public static readonly string[][] Labels = Scales.Select(s => s.Select(z => z.Name).ToArray()).ToArray();
    public static readonly double[] First = Scales.Select(s => s[1].From).ToArray();
    public static readonly double[] Second = Scales.Select(s => s[2].From).ToArray();
    public const double PitchPadLowerEdge = 84.82;
    public static int Zone(int i, double value) => value < First[i] ? 0 : value < Second[i] ? 1 : 2;
    public static DisplayScale Scale(int i) => new(Low[i], High[i]);
    public static string Color(int i, int zone) => zone switch
    {
        1 => "ZoneNeutral",
        0 when i == 3 => "PracticeOutside",
        _ => (i < 2) == (zone == 0) ? "ZoneFem" : "ZoneMasc"
    };
}
