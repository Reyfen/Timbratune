using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Controls;

/// <summary>Left edges in bar coordinates. Widths come from the actual shaped labels.</summary>
internal static class ZoneLabels
{
    internal readonly record struct Label(double Value, double Left, double Width);

    internal static Label[] Place(IReadOnlyList<Zone> zones, DisplayScale scale, double width,
        Func<double, double> measure, double gap = 4)
    {
        if (width <= 0 || scale.Hi <= scale.Lo) return [];
        var limits = new List<Label>(zones.Count + 2);
        for (int i = 1; i < zones.Count; i++)
        {
            double value = zones[i].From;
            if (value <= scale.Lo || value >= scale.Hi) continue;
            double size = measure(value);
            limits.Add(new(value, scale.Position(value) * width - size / 2, size));
        }

        // Subtract the packed widths. Non-overlap now just means nondecreasing
        // offsets. Pool adjacent out-of-order groups at their mean to minimize
        // total squared displacement (an isolated collision splits equally).
        int count = limits.Count;
        double packed = limits.Sum(l => l.Width) + gap * Math.Max(0, count - 1);
        double fit = packed > width ? width / packed : 1;
        double slack = Math.Max(0, width - packed);
        var groups = new (double Offset, int Count)[count];
        int n = 0;
        double prefix = 0;
        foreach (var label in limits)
        {
            groups[n++] = (label.Left - prefix, 1);
            prefix += label.Width + gap;
            while (n > 1 && groups[n - 2].Offset > groups[n - 1].Offset)
            {
                var b = groups[--n];
                var a = groups[n - 1];
                int length = a.Count + b.Count;
                groups[n - 1] = ((a.Offset * a.Count + b.Offset * b.Count) / length, length);
            }
        }

        prefix = 0;
        int index = 0;
        for (int i = 0; i < n; i++)
        {
            double offset = Math.Clamp(groups[i].Offset, 0, slack);
            for (int j = 0; j < groups[i].Count; j++, index++)
            {
                var label = limits[index];
                limits[index] = new(label.Value, (prefix + offset) * fit, label.Width * fit);
                prefix += label.Width + gap;
            }
        }

        // Ends never displace a limit. Keep each independently if it still fits.
        double lo = measure(scale.Lo), hi = measure(scale.Hi);
        if (lo <= width && (count == 0 || lo + gap <= limits[0].Left))
            limits.Insert(0, new(scale.Lo, 0, lo));
        if (hi <= width && (limits.Count == 0 || limits[^1].Left + limits[^1].Width + gap <= width - hi))
            limits.Add(new(scale.Hi, width - hi, hi));
        return limits.ToArray();
    }
}
