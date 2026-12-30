using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Core.Analysis;

/// <summary>Matches only the mean and spread of the two measures. Keep the original spectral data.</summary>
public static class CommunityWeight
{
    public const string Estimator = "community-h1a3c-v1";
    public const string Guide = "The community engine gives a rough estimate that cannot be compared with the official build.";
    public const string Caption = "Rough estimate from spectral tilt";

    public static double ToDb(double h1a3c) => 0.3092 * h1a3c - 14.7846;

    internal static void Mark(AnalysisResult result)
    {
        if (result.Metrics.Weight is { } weight) weight.Estimator = Estimator;
    }
}

/// <summary>Select the source column and units together, even on quick live updates with no take.</summary>
public readonly record struct WeightReading(string? Estimator)
{
    public static WeightReading Of(Recording? take) => new(take?.Weight?.Estimator);
    public bool IsCommunity => Estimator == CommunityWeight.Estimator;
    public MetricInfo Source => IsCommunity ? WeightModule.Weight : WeightModule.Perceived;

    public double? Estimate(double? raw) => IsCommunity
        ? raw is double v && double.IsFinite(v) ? CommunityWeight.ToDb(v) : null
        : WeightScale.Estimate(raw);

    public Quartiles? Range(Quartiles? raw)
    {
        if (!IsCommunity) return WeightScale.ToDb(raw);
        return raw != null && raw.P25 <= raw.P50 && raw.P50 <= raw.P75 &&
            Estimate(raw.P25) is double lo && Estimate(raw.P50) is double mid && Estimate(raw.P75) is double hi
            ? new(lo, mid, hi, raw.Count) : null;
    }

    public static double? Take(Recording recording)
    {
        var weight = recording.Weight;
        var reading = Of(recording);
        return reading.Estimate(reading.IsCommunity ? weight?.H1a3cDb : weight?.Score);
    }
}
