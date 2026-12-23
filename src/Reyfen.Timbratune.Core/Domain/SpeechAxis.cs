using Reyfen.Timbratune.Core.Analysis;

namespace Reyfen.Timbratune.Core.Domain;

/// <summary>Shared whole-take time scale. Measurements and axis labels stay in recording seconds.</summary>
public sealed class SpeechAxis
{
    public readonly record struct Break(double Start, double End, double RemovedBefore);
    private const double Width = .55;
    private readonly List<Break> _breaks = [];
    public IReadOnlyList<Break> Breaks => _breaks;
    public double Removed { get; private set; }

    private SpeechAxis() { }

    public static SpeechAxis? ForTake(IReadOnlyList<TimedValue> voiced, double elapsed)
    {
        if (voiced.Count == 0) return null;
        SpeechAxis? scale = null;
        double last = 0;
        for (int i = 0; i <= voiced.Count; i++)
        {
            double next = i < voiced.Count ? voiced[i].T : elapsed;
            if (next - last >= 2)
            {
                scale ??= new SpeechAxis();
                // Preserve both onsets and the tail of a trailing weight window.
                double left = last == 0 ? 0 : last + .6;
                double right = next - .15;
                scale._breaks.Add(new(left, right, scale.Removed));
                scale.Removed += right - left - Width;
            }
            last = next;
        }
        return scale;
    }

    public double Project(double t)
    {
        int lo = 0, hi = _breaks.Count;
        while (lo < hi)
        {
            int mid = (lo + hi) / 2;
            if (_breaks[mid].End < t) lo = mid + 1;
            else hi = mid;
        }
        if (lo == _breaks.Count) return t - Removed;
        var gap = _breaks[lo];
        if (t <= gap.Start) return t - gap.RemovedBefore;
        return gap.Start - gap.RemovedBefore + Width * ((t - gap.Start) / (gap.End - gap.Start));
    }
}
