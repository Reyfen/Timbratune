using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Core.Domain;

/// <summary>
/// Maps the stored estimate (1 to 7) to the dB scale the app has shown since 0.4.0. From 0.5.0 it is a scale of heaviness, not a measured H2/H1 ratio.
/// Keep the original estimate in archives. Never apply this to legacy H1*–A3* measurements.
/// </summary>
public static class WeightScale
{
    public const double DefaultLow = -16;
    public const double MediumFrom = -13;
    public const double HeavyFrom = -12;
    public const double DefaultHigh = -7;
    public const double LiveLabelMarginDb = .15;

    public static string Guide =>
        FormattableString.Invariant($"Light below {MediumFrom} dB · Medium from {MediumFrom} to below {HeavyFrom} dB · Heavy at {HeavyFrom} dB and above");

    private const double CenterDb = -12.82799287;
    private const double DbPerPoint = 2.09227111;

    public static double ToDb(double score) =>
        score is >= 1 and <= 7 ? CenterDb + DbPerPoint * (score - 4) : double.NaN;

    public static double? Estimate(double? score) =>
        score is >= 1 and <= 7 ? ToDb(score.Value) : null;

    public static Quartiles? ToDb(Quartiles? raw) =>
        raw is { P25: >= 1, P75: <= 7 } && raw.P25 <= raw.P50 && raw.P50 <= raw.P75
            ? new(ToDb(raw.P25), ToDb(raw.P50), ToDb(raw.P75), raw.Count)
            : null;
}
