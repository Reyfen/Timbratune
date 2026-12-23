using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Core.Analysis;

public static class SpeechStatistics
{
    public static Quartiles? Distribution(IEnumerable<double> observations)
    {
        var sorted = observations.Where(double.IsFinite).ToArray();
        if (sorted.Length == 0) return null;
        Array.Sort(sorted);
        double At(double p)
        {
            double i = p * (sorted.Length - 1);
            int k = (int)i;
            return sorted[k] + (i - k) * (sorted[(int)Math.Ceiling(i)] - sorted[k]);
        }
        return new(At(.25), At(.5), At(.75), sorted.Length);
    }

    // Work on voiced frames only. Break a local window at an abrupt register
    // jump (>7 semitones) or a phrase gap. A smooth rise can cross the same range.
    private static bool Split(TimedValue a, TimedValue b) =>
        b.T - a.T > .35 || Math.Max(a.Value, b.Value) > 1.49831 * Math.Min(a.Value, b.Value);

    /// <summary>Local pitch SD in Hz, sampled on voiced speech every ~100 ms. NaNs break the live trace.</summary>
    public static List<TimedValue> Movement(IReadOnlyList<TimedValue> voiced)
    {
        var line = new List<TimedValue>();
        int start = 0;
        while (start < voiced.Count)
        {
            int end = start + 1;
            while (end < voiced.Count && !Split(voiced[end - 1], voiced[end])) end++;
            int left = start, right = start;
            double sum = 0, squares = 0, next = voiced[start].T;
            bool separate = line.Count != 0;
            for (int i = start; i < end; i++)
            {
                double t = voiced[i].T;
                if (t + .0001 < next) continue;
                next = t + .1;
                while (right < end && voiced[right].T <= t + .6)
                {
                    var v = voiced[right++].Value;
                    sum += v;
                    squares += v * v;
                }
                while (left < i && voiced[left].T < t - .6)
                {
                    var v = voiced[left++].Value;
                    sum -= v;
                    squares -= v * v;
                }
                int n = right - left;
                if (n < 12) continue;
                if (separate) line.Add(new((line[^1].T + t) / 2, double.NaN));
                separate = false;
                line.Add(new(t, Math.Sqrt(Math.Max(0, (squares - sum * sum / n) / (n - 1)))));
            }
            start = end;
        }
        return line;
    }

    public static SpeechSummary Summarize(TakeSeries series, RecordingDetail detail)
    {
        var summary = new SpeechSummary();
        Visit(series, detail.Phrases, summary, Add);
        return summary;

        void Add(string name, List<TimedValue> points)
        {
            if (Distribution(points.Select(p => p.Value)) is { } q) summary.Ranges[name] = q;
            if (detail.Trends == null) return;
            var slices = detail.Trends.Points;
            var medians = summary.MediansBySlice[name] = new(slices.Count);
            int next = 0;
            for (int i = 0; i < slices.Count; i++)
            {
                var slice = slices[i];
                while (next < points.Count && points[next].T < slice.Start) next++;
                int start = next;
                while (next < points.Count && (points[next].T < slice.End ||
                       (i == slices.Count - 1 && points[next].T <= slice.End))) next++;
                medians.Add(Distribution(points.Skip(start).Take(next - start).Select(p => p.Value))?.P50);
            }
        }
    }

    internal static void Visit(TakeSeries series, List<Phrase> phrases, SpeechSummary summary, Action<string, List<TimedValue>> add)
    {
        var pitch = new List<TimedValue>();
        if (series.Series.TryGetValue(TakeSeries.Pitch, out var track))
            for (int i = 0; i < Math.Min(track.T.Count, track.Values.Count); i++)
                if (track.Values[i] is double hz && hz > 0 && double.IsFinite(hz)) pitch.Add(new(track.T[i], hz));

        foreach (var (name, frames) in series.Series)
        {
            // The other tracks are already voice/vowel/window gated.
            if (name == TakeSeries.Pitch) add(name, pitch);
            else add(name, Samples(frames, name == TakeSeries.Loudness ? pitch : null).ToList());
        }
        add("pitch_sd", Movement(pitch));
        CountEndings(pitch, phrases, summary);
    }

    private static IEnumerable<TimedValue> Samples(FrameSeries frames, List<TimedValue>? voiced)
    {
        int j = 0;
        for (int i = 0; i < Math.Min(frames.T.Count, frames.Values.Count); i++)
        {
            if (frames.Values[i] is not double v || !double.IsFinite(v)) continue;
            double t = frames.T[i];
            if (voiced != null)
            {
                while (j < voiced.Count && voiced[j].T < t - .015) j++;
                if (j == voiced.Count || voiced[j].T > t + .015 || v <= -100) continue;
            }
            yield return new(t, v);
        }
    }

    // Compare the final 120 ms with the preceding 240 ms, allowing short
    // consonants. Require at least 60 ms of pitch on each side.
    private static void CountEndings(List<TimedValue> pitch, List<Phrase> phrases, SpeechSummary summary)
    {
        int next = 0;
        foreach (var phrase in phrases)
        {
            while (next < pitch.Count && pitch[next].T <= phrase.End) next++;
            if (next == 0 || phrase.End - pitch[next - 1].T > .3) continue;
            double end = pitch[next - 1].T;
            List<double> before = [], after = [];
            for (int i = next - 1; i >= 0 && pitch[i].T >= Math.Max(phrase.Start, end - .36); i--)
            {
                if (i < next - 1 && Split(pitch[i], pitch[i + 1])) break;
                (pitch[i].T > end - .12 ? after : before).Add(pitch[i].Value);
            }
            if (after.Count < 6 || before.Count < 6) continue;
            double delta = 12 * Math.Log2(Distribution(after)!.P50 / Distribution(before)!.P50);
            if (delta >= 1.5) summary.Rising++;
            else if (delta <= -1.5) summary.Falling++;
            else summary.Level++;
        }
    }
}
