using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Domain;

namespace Reyfen.Timbratune.Shared;

/// <summary>One recording's label, advanced on the analysis thread before the UI can coalesce updates.</summary>
internal sealed class LiveWeightLabel
{
    internal const double FreshSeconds = .65;
    internal Zone? Current { get; private set; }

    internal void Update(LiveSnapshot snapshot)
    {
        var line = snapshot.Series[snapshot.WeightReading.Source];
        if (snapshot.WeightUnavailable || line.Count == 0 ||
            snapshot.Elapsed - snapshot.SegmentStart - line[^1].T > FreshSeconds)
        {
            Current = null;
            return;
        }

        var raw = snapshot.WeightReading.IsCommunity ? RecentMedian(line) : line[^1].Value;
        Current = Next(Current, snapshot.WeightReading.Estimate(raw));
    }

    // The community source has one raw value per voiced frame. The official score already covers a window.
    private static double RecentMedian(IReadOnlyList<TimedValue> line)
    {
        const double seconds = 2;
        var values = new List<double>();
        for (int i = line.Count - 1; i >= 0 && line[i].T > line[^1].T - seconds; i--)
            if (double.IsFinite(line[i].Value)) values.Add(line[i].Value);
        if (values.Count == 0) return double.NaN;
        values.Sort();
        int half = values.Count / 2;
        return values.Count % 2 == 1 ? values[half] : (values[half - 1] + values[half]) / 2;
    }

    // Test both boundaries against the previous label, so a jump can cross both at once.
    internal static Zone? Next(Zone? previous, double? db)
    {
        if (db is not double value || !double.IsFinite(value)) return null;
        var zones = Zones.PerceivedWeight;
        if (previous is null) return Zones.ZoneOf(zones, value);
        const double margin = WeightScale.LiveLabelMarginDb;
        if (value >= WeightScale.HeavyFrom + (previous == zones[2] ? -margin : margin)) return zones[2];
        if (value >= WeightScale.MediumFrom + (previous == zones[0] ? margin : -margin)) return zones[1];
        return zones[0];
    }
}
