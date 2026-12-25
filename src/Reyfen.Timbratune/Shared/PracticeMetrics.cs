using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Shared;

/// <summary>Raw thresholds are shared with Analysis. Only displayed positions are clamped.</summary>
public static class PracticeMetrics
{
    public static double? Reported(MetricInfo metric, Recording recording, SpeechSummary? speech)
    {
        var median = speech?.Ranges.GetValueOrDefault(metric.Name)?.P50;
        var value = median ?? (speech != null && metric.Name is "pitch_sd" or "loudness" ? null : metric.Take?.Invoke(recording));
        return value is double x && double.IsFinite(x) ? x : null;
    }

    public static readonly string[] Names = ["Size", "Weight", "Pitch", "Variability"];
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
    public static double Position(int i, double value) => Math.Clamp((value - Low[i]) / (High[i] - Low[i]), 0, 1);
    public static string Color(int i, int zone) => zone switch
    {
        1 => "ZoneNeutral",
        0 when i == 3 => "PracticeOutside",
        _ => (i < 2) == (zone == 0) ? "ZoneFem" : "ZoneMasc"
    };
}
