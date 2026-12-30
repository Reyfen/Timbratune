using Reyfen.Timbratune.Core.Analysis;

namespace Reyfen.Timbratune.Shared;

public readonly record struct MeterReading(double? Current, double? Q1, double? Q3)
{
    public DisplayScale? Scale { get; init; }

    public MeterReading WithWeightScale(DisplayScale previous) =>
        this with { Scale = previous.Include(Current).Include(Q1).Include(Q3) };

    // One observation per 50 ms audio bin. Recompute from the revised tail, so late
    // weight corrections replace earlier estimates and UI refreshes cannot bias history.
    public static MeterReading From(IReadOnlyList<TimedValue> samples, double elapsed)
    {
        Span<double> window = stackalloc double[201];
        int n = 0;
        double? current = null;
        long previous = long.MinValue;
        for (var i = samples.Count - 1; i >= 0; i--)
        {
            var p = samples[i];
            if (p.T < elapsed - 10) break;
            if (p.T > elapsed || !double.IsFinite(p.Value) || !double.IsFinite(p.T)) continue;
            var bin = (long)Math.Floor(20 * p.T + 1e-7);
            if (bin == previous) continue;
            previous = bin;
            if (n == 0 && elapsed - p.T <= .65) current = p.Value;
            window[n++] = p.Value;
            if (n == window.Length) break;
        }
        if (n < 4) return new(current, null, null);
        var values = window[..n];
        values.Sort();
        return new(current, At(values, .25), At(values, .75));
    }

    private static double At(ReadOnlySpan<double> sorted, double p)
    {
        double index = (sorted.Length - 1) * p;
        int i = (int)index;
        return sorted[i] + (sorted[i + 1] - sorted[i]) * (index - i);
    }
}
