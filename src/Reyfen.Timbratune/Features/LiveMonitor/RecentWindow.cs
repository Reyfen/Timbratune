using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Domain;

namespace Reyfen.Timbratune.Features.LiveMonitor;

public static class RecentWindow
{
    /// <summary>
    /// The smoothed line over <paramref name="points"/> (sorted by time). The points are
    /// split into stretches wherever two neighbours are more than MaxGap apart; each
    /// stretch is smoothed on its own (a window never reaches across a pause) on the grid
    /// k·step, plus its first and last point's times so the line reaches "now". Stretches
    /// are separated by a NaN, and grid times before <paramref name="from"/> are skipped.
    /// When <paramref name="now"/> is given and the last stretch is still going (its last
    /// point is at most MaxGap before now), the line is extended to now by prediction.
    /// With <see cref="SmoothingSpec.BridgeGap"/>, short gaps are joined instead, except
    /// across any time in <paramref name="keepBreaksAt"/> (e.g. phrase ends).
    /// </summary>
    public static List<TimedValue> Smooth(IReadOnlyList<TimedValue> points, SmoothingSpec spec, double from = 0, double? now = null,
        IReadOnlyList<double>? keepBreaksAt = null, IReadOnlyList<double>? splitAt = null)
    {
        int boundary = 0;
        var raw = new List<TimedValue>(Math.Max(16, points.Count / 2));
        var scratch = new double[16];
        double? previousEnd = null; // last drawn time of the previous stretch
        var first = 0;
        while (first < points.Count)
        {
            var last = first;
            while (splitAt != null && boundary < splitAt.Count && splitAt[boundary] <= points[first].T) boundary++;
            double stop = splitAt != null && boundary < splitAt.Count ? splitAt[boundary] : double.PositiveInfinity;
            while (last + 1 < points.Count && points[last + 1].T < stop && points[last + 1].T - points[last].T <= spec.MaxGap) last++;
            if (points[last].T >= from)
            {
                if (scratch.Length < last - first + 1) scratch = new double[last - first + 1];
                var stretch = new List<TimedValue>();
                SmoothStretch(points, first, last, spec, from, stretch, scratch);
                if (spec.MaxStepRatio is { } ratio) stretch = BreakJumps(stretch, ratio);
                var ongoing = last == points.Count - 1 && now is { } n && n - points[last].T <= spec.MaxGap ? now : null;
                Predict(stretch, points[last].T, spec, ongoing);
                // Polished per stretch, so the light mean never reaches across a bridge (or a break).
                stretch = Polish(stretch, spec.PolishRadius);
                var drawn = stretch.FindIndex(p => !double.IsNaN(p.Value));
                // A stretch too short to show anything is skipped, so it neither breaks nor ends a bridge.
                if (spec.BridgeGap is null || drawn >= 0)
                {
                    if (raw.Count > 0 && !Bridges(spec, previousEnd, drawn >= 0 ? stretch[drawn].T : points[first].T, keepBreaksAt))
                        raw.Add(new TimedValue(points[first].T, double.NaN));
                    raw.AddRange(stretch);
                    if (FindLast(stretch) is { } end) previousEnd = end.T;
                }
            }
            first = last + 1;
        }
        return raw;
    }

    // Pitch can move the window boundary, never the size estimate. Require
    // stable pitch on both sides and enough formants to draw both stretches.
    public static List<double> SizeBreaks(IReadOnlyList<TimedValue> pitch, IReadOnlyList<TimedValue> size)
    {
        List<double> result = [];
        int j = 0;
        for (int i = 12; i + 11 < pitch.Count; i++)
        {
            double left = pitch[i - 1].Value, right = pitch[i].Value;
            if (Math.Max(left, right) < 1.5 * Math.Min(left, right) || pitch[i].T - pitch[i - 1].T > .8) continue;
            if (pitch[i - 1].T - pitch[i - 12].T > .24 || pitch[i + 11].T - pitch[i].T > .24) continue;
            int stable = 0;
            for (int k = 0; k < 12; k++)
                if (Math.Abs(pitch[i - 1 - k].Value / left - 1) < .15 &&
                    Math.Abs(pitch[i + k].Value / right - 1) < .15) stable++;
            if (stable < 10) continue;
            double split = (pitch[i].T + pitch[i - 1].T) * .5;
            if (result.Count > 0 && split - result[^1] < .6) continue;
            while (j < size.Count && size[j].T < split) j++;
            if (j >= 6 && j + 5 < size.Count && size[j + 5].T - split < .5 && split - size[j - 6].T < .5)
                result.Add(split);
        }
        return result;
    }

    /// <summary>Whether the gap from <paramref name="end"/> to <paramref name="start"/> is drawn as a straight line.</summary>
    private static bool Bridges(SmoothingSpec spec, double? end, double start, IReadOnlyList<double>? keepBreaksAt)
    {
        if (spec.BridgeGap is not { } gap || end is not { } e || start - e > gap) return false;
        if (keepBreaksAt is not null)
            foreach (var t in keepBreaksAt)
                if (t > e && t < start) return false;
        return true;
    }

    private static void SmoothStretch(IReadOnlyList<TimedValue> points, int first, int last, SmoothingSpec spec, double from,
        List<TimedValue> output, double[] scratch)
    {
        var t0 = points[first].T;
        var t1 = points[last].T;
        var times = new List<double> { t0 };
        for (var k = (long)Math.Floor(t0 / spec.Step) + 1; k * spec.Step < t1 - 1e-9; k++) times.Add(k * spec.Step);
        if (t1 > t0) times.Add(t1);

        int lo = first, hi = first;
        foreach (var g in times)
        {
            while (lo <= last && points[lo].T < g - spec.HalfWidth) lo++;
            while (hi <= last && points[hi].T <= g + spec.HalfWidth) hi++;
            if (g < from) continue;
            var n = hi - lo;
            output.Add(new TimedValue(g, n < spec.MinimumCount ? double.NaN : Statistic(points, lo, n, spec.Statistic, scratch)));
        }
    }

    private static List<TimedValue> BreakJumps(List<TimedValue> line, double ratio)
    {
        // Most stretches have no jump: then the line is returned as is (no copy).
        var any = false;
        for (var i = 1; i < line.Count && !any; i++)
        {
            double a = line[i - 1].Value, b = line[i].Value;
            any = !double.IsNaN(a) && !double.IsNaN(b) && a > 0 && b > 0 && Math.Max(a, b) / Math.Min(a, b) > ratio;
        }
        if (!any) return line;
        var result = new List<TimedValue>(line.Count + 4);
        for (var i = 0; i < line.Count; i++)
        {
            if (i > 0 && line[i - 1].Value is var a && line[i].Value is var b && !double.IsNaN(a) && !double.IsNaN(b)
                && a > 0 && b > 0 && Math.Max(a, b) / Math.Min(a, b) > ratio)
                result.Add(new TimedValue(0.5 * (line[i - 1].T + line[i].T), double.NaN));
            result.Add(line[i]);
        }
        return result;
    }

    /// <summary>
    /// Blends the stretch's unsettled tail (windows missing future data) toward a damped
    /// trend of its settled part, and extends it to <paramref name="now"/> when given.
    /// </summary>
    private static void Predict(List<TimedValue> line, double end, SmoothingSpec spec, double? now)
    {
        // The last settled value: its window saw a full half-width of future.
        var settled = -1;
        for (var i = line.Count - 1; i >= 0; i--)
        {
            if (line[i].T <= end - spec.SettledCoverage * spec.HalfWidth + 1e-9 && !double.IsNaN(line[i].Value))
            {
                settled = i;
                break;
            }
        }
        if (settled < 0)
        {
            // Too short to have settled yet: hold the newest value until it has.
            if (now is { } t && FindLast(line) is { } newest && t > line[^1].T) line.Add(new TimedValue(t, newest.Value));
            return;
        }

        var anchor = line[settled];
        var slope = Slope(line, settled, spec.TrendSeconds);
        double Prediction(double t) => anchor.Value + spec.TrendDamping * slope * (t - anchor.T);

        for (var i = settled + 1; i < line.Count; i++)
        {
            var g = line[i].T;
            var coverage = Math.Clamp((end - g) / (spec.SettledCoverage * spec.HalfWidth), 0, 1);
            var trust = spec.MinimumTrust + (1 - spec.MinimumTrust) * coverage;
            var own = line[i].Value;
            line[i] = new TimedValue(g, double.IsNaN(own) ? Prediction(g) : trust * own + (1 - trust) * Prediction(g));
        }
        if (now is { } current && current > line[^1].T)
        {
            // The newest window's own estimate carries its minimum trust into "now" as well.
            var own = line[^1].Value;
            line.Add(new TimedValue(current, spec.MinimumTrust * own + (1 - spec.MinimumTrust) * Prediction(current)));
        }
    }

    /// <summary>Least-squares slope of the line over the <paramref name="seconds"/> up to index <paramref name="at"/>.</summary>
    private static double Slope(List<TimedValue> line, int at, double seconds)
    {
        double st = 0, sv = 0, stt = 0, stv = 0;
        var n = 0;
        for (var i = at; i >= 0 && line[i].T >= line[at].T - seconds; i--)
        {
            if (double.IsNaN(line[i].Value)) break;
            var t = line[i].T - line[at].T;
            st += t;
            sv += line[i].Value;
            stt += t * t;
            stv += t * line[i].Value;
            n++;
        }
        var denominator = n * stt - st * st;
        return n < 3 || denominator <= 0 ? 0 : (n * stv - st * sv) / denominator;
    }

    private static TimedValue? FindLast(List<TimedValue> line)
    {
        for (var i = line.Count - 1; i >= 0; i--)
            if (!double.IsNaN(line[i].Value)) return line[i];
        return null;
    }

    private static double Statistic(IReadOnlyList<TimedValue> points, int lo, int n, WindowStatistic statistic, double[] scratch)
    {
        switch (statistic)
        {
            case WindowStatistic.Median:
            {
                var span = scratch.AsSpan(0, n);
                for (var i = 0; i < n; i++) span[i] = points[lo + i].Value;
                span.Sort();
                return n % 2 == 1 ? span[n / 2] : 0.5 * (span[n / 2 - 1] + span[n / 2]);
            }
            case WindowStatistic.EnergyMean:
            {
                double sum = 0;
                for (var i = 0; i < n; i++) sum += Math.Pow(10, 0.1 * points[lo + i].Value);
                return sum > 0 ? 10 * Math.Log10(sum / n) : -300;
            }
            default:
            {
                if (n < 2) return double.NaN;
                double sum = 0, sumSquares = 0;
                for (var i = 0; i < n; i++)
                {
                    var v = points[lo + i].Value;
                    sum += v;
                    sumSquares += v * v;
                }
                return Math.Sqrt(Math.Max(0, (sumSquares - sum * sum / n) / (n - 1)));
            }
        }
    }

    /// <summary>A short centred mean over neighbouring grid values, never across a break.</summary>
    /// <remarks>In place: the original values are read from a reused scratch copy (same arithmetic, no new list).</remarks>
    private static List<TimedValue> Polish(List<TimedValue> line, int radius)
    {
        if (radius <= 0) return line;
        var values = s_polishScratch is { } scratch && scratch.Length >= line.Count ? scratch : s_polishScratch = new double[Math.Max(line.Count, 256)];
        for (var i = 0; i < line.Count; i++) values[i] = line[i].Value;
        for (var i = 0; i < line.Count; i++)
        {
            if (double.IsNaN(values[i])) continue;
            double sum = values[i];
            var n = 1;
            for (var j = i - 1; j >= Math.Max(0, i - radius) && !double.IsNaN(values[j]); j--) { sum += values[j]; n++; }
            for (var j = i + 1; j <= Math.Min(line.Count - 1, i + radius) && !double.IsNaN(values[j]); j++) { sum += values[j]; n++; }
            line[i] = new TimedValue(line[i].T, sum / n);
        }
        return line;
    }

    [ThreadStatic] private static double[]? s_polishScratch;

    /// <summary>The points from the first one at or after <paramref name="from"/> (binary search).</summary>
    public static IReadOnlyList<TimedValue> From(IReadOnlyList<TimedValue> points, double from)
    {
        int lo = 0, hi = points.Count;
        while (lo < hi)
        {
            var mid = (lo + hi) / 2;
            if (points[mid].T < from) lo = mid + 1;
            else hi = mid;
        }
        if (lo == 0) return points;
        return new Tail(points, lo); // a view, not a copy (this runs for every line on every live update)
    }

    /// <summary>The points of <paramref name="source"/> from index <paramref name="start"/> on.</summary>
    private sealed class Tail(IReadOnlyList<TimedValue> source, int start) : IReadOnlyList<TimedValue>
    {
        public TimedValue this[int index] => source[start + index];
        public int Count => source.Count - start;

        public IEnumerator<TimedValue> GetEnumerator()
        {
            for (var i = start; i < source.Count; i++) yield return source[i];
        }

        System.Collections.IEnumerator System.Collections.IEnumerable.GetEnumerator() => GetEnumerator();
    }
}
