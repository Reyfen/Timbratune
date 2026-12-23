using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Domain;
using Frame = Reyfen.Timbratune.Features.LiveMonitor.LiveTimelinesViewModel.Frame;

namespace Reyfen.Timbratune.Features.LiveMonitor;

/// <summary>Archive finished graph lines, never microphone samples or analysis trackers.</summary>
internal sealed class LiveChartHistory
{
    private Frame? _tail;
    private double _origin, _seam;
    private List<TimedValue>[]? _past;

    internal Frame Compute(LiveSnapshot snapshot, IReadOnlyList<LiveLine> lines, double? window)
    {
        double origin = snapshot.SegmentStart, elapsed = snapshot.Elapsed;
        var local = LiveTimelinesViewModel.Compute(snapshot with { Elapsed = elapsed - origin }, lines);
        if (origin != _origin)
        {
            _seam = origin + .7;
            _past ??= Enumerable.Range(0, lines.Count + 1).Select(_ => new List<TimedValue>()).ToArray();
            if (_tail != null)
            {
                for (int i = 0; i < _past.Length; i++)
                {
                    var history = _past[i];
                    var previous = i == lines.Count ? _tail.PitchLine : _tail.Lines[i];
                    foreach (var p in previous)
                    {
                        double t = _origin + p.T;
                        if (t >= _seam) break;
                        if (_origin > 0 && p.T < .7) continue;
                        history.Add(p with { T = t });
                    }
                    Compact(history, elapsed);
                }
            }
            _origin = origin;
        }
        _tail = local;
        if (origin == 0 && window == null) return local;
        double start = window.HasValue ? Math.Max(0, elapsed - window.Value) : 0;
        IReadOnlyList<TimedValue> Join(int i, IReadOnlyList<TimedValue> current)
        {
            var result = new List<TimedValue>((_past?[i].Count ?? 0) + current.Count);
            if (_past != null)
                foreach (var p in _past[i]) if (p.T >= start) result.Add(p);
            foreach (var p in current)
            {
                double t = p.T + origin;
                if (t >= start && t >= _seam) result.Add(p with { T = t });
            }
            return result;
        }
        var pitch = Join(lines.Count, local.PitchLine);
        // On long takes the overview can be coarser than a pause. Never mistake
        // downsampling for silence. Fixed-length views always show wall time.
        var scale = window == null && elapsed < 1800
            ? SpeechAxis.ForTake(pitch.Where(p => double.IsFinite(p.Value)).ToArray(), elapsed) : null;
        return local with
        {
            Elapsed = elapsed, AxisStart = start, AxisDuration = window ?? LiveTimelinesViewModel.AxisFor(elapsed),
            PitchLine = pitch, Lines = local.Lines.Select((line, i) => Join(i, line)).ToArray(), Scale = scale
        };
    }

    private static void Compact(List<TimedValue> points, double now)
    {
        // Keep the entire 120 s selectable window at display resolution.
        int older = points.FindIndex(p => p.T >= now - 121);
        if (older < 0) older = points.Count;
        if (older < 4096) return;
        int n = 0;
        for (int i = 0; i + 1 < older; i += 2)
        {
            // Preserve a gap marker instead of drawing across a pause.
            points[n++] = double.IsFinite(points[i].Value) ? points[i + 1] : points[i];
        }
        points.RemoveRange(n, older - n);
    }
}
