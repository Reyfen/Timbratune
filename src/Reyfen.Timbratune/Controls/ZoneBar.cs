using System.Globalization;
using Avalonia;
using Reyfen.Timbratune.Core.Models;
using Avalonia.Media;
using Reyfen.Timbratune.Core.Domain;

namespace Reyfen.Timbratune.Controls;

/// <summary>
/// Port of ZoneBar.tsx: coloured zone segments over [Lo, Hi] with a marker
/// at Value, and the Lo / Hi labels underneath.
/// </summary>
public sealed class ZoneBar : ThemedControl
{
    public static readonly StyledProperty<Quartiles?> RangeProperty =
        AvaloniaProperty.Register<ZoneBar, Quartiles?>(nameof(Range));
    public Quartiles? Range { get => GetValue(RangeProperty); set => SetValue(RangeProperty, value); }

    public static readonly StyledProperty<IReadOnlyList<Zone>?> ZonesProperty =
        AvaloniaProperty.Register<ZoneBar, IReadOnlyList<Zone>?>(nameof(Zones));
    public static readonly StyledProperty<double?> ValueProperty =
        AvaloniaProperty.Register<ZoneBar, double?>(nameof(Value));
    public static readonly StyledProperty<double> LoProperty =
        AvaloniaProperty.Register<ZoneBar, double>(nameof(Lo));
    public static readonly StyledProperty<double> HiProperty =
        AvaloniaProperty.Register<ZoneBar, double>(nameof(Hi), 1);

    static ZoneBar() => RedrawOn<ZoneBar>(RangeProperty, ZonesProperty, ValueProperty, LoProperty, HiProperty);

    public IReadOnlyList<Zone>? Zones { get => GetValue(ZonesProperty); set => SetValue(ZonesProperty, value); }
    public double? Value { get => GetValue(ValueProperty); set => SetValue(ValueProperty, value); }
    public double Lo { get => GetValue(LoProperty); set => SetValue(LoProperty, value); }
    public double Hi { get => GetValue(HiProperty); set => SetValue(HiProperty, value); }

    private const double BarHeight = 12;
    private const double LabelHeight = 16;

    protected override Size MeasureOverride(Size availableSize) =>
        new(double.IsInfinity(availableSize.Width) ? 200 : availableSize.Width, BarHeight + 6 + LabelHeight);

    internal static void Guides(DrawingContext ctx, Quartiles? range, double left, double right,
        Func<double, double> y, IBrush ink)
    {
        if (range is not { Count: >= 4 } q) return;
        var edge = new Pen(ink, 1) { DashStyle = new DashStyle([2, 4], 0) };
        var median = new Pen(ink, 1.5) { DashStyle = new DashStyle([5, 3], 0) };
        void Rule(double v, Pen pen) => ctx.DrawLine(pen, new Point(left, y(v)), new Point(right, y(v)));
        using (ctx.PushOpacity(.6))
        {
            Rule(q.P25, edge);
            Rule(q.P75, edge);
            Rule(q.P50, median);
        }
    }

    public override void Render(DrawingContext ctx)
    {
        if (!IsOnScreen) return;
        using var perf = Diagnostics.Perf.Measure("render.ZoneBar");
        var w = Bounds.Width;
        double low = Lo, high = Hi;
        var q = Range is { Count: >= 4 } range ? range : null;
        if (q != null)
        {
            low = Math.Min(low, Math.Floor(q.P25));
            high = Math.Max(high, Math.Ceiling(q.P75));
        }
        var span = high - low;
        if (w < 7 || span <= 0) return;
        var barTop = 3.0;

        using (ctx.PushClip(new RoundedRect(new Rect(0, barTop, w, BarHeight), BarHeight / 2)))
        {
            ctx.FillRectangle(B("LineSoft"), new Rect(0, barTop, w, BarHeight));
            var zones = Zones ?? [];
            for (int i = 0; i < zones.Count; i++)
            {
                var z = zones[i];
                var start = i == 0 ? low : Math.Max(low, z.From);
                var end = i == zones.Count - 1 ? high : Math.Min(high, z.To);
                var left = (start - low) / span * w;
                var width = (end - start) / span * w;
                if (width > 0) ctx.FillRectangle(new SolidColorBrush(ZoneColor(z.Color)), new Rect(left, barTop, width, BarHeight));
            }
            if (ReferenceEquals(zones, Core.Domain.Zones.Pitch) && low < Shared.PracticeMetrics.PitchPadLowerEdge)
                ctx.FillRectangle(B("PracticeOutside"), new Rect(0, barTop, (Shared.PracticeMetrics.PitchPadLowerEdge - low) / span * w, BarHeight));
        }

        if (q != null && q.P75 > q.P25)
        {
            double left = Math.Clamp((q.P25 - low) / span * w, 1, w - 1);
            double right = Math.Clamp((q.P75 - low) / span * w, 1, w - 1);
            var box = new RoundedRect(new Rect(left, barTop - 1, right - left, BarHeight + 2), 3);
            ctx.DrawRectangle(null, new Pen(B("Card"), 3), box);
            ctx.DrawRectangle(null, new Pen(B("InkStrong"), 1.4), box);
        }
        if (Value is { } v)
        {
            var x = Math.Clamp((v - low) / span, 0, 1) * w;
            var marker = new Rect(Math.Clamp(x - 3, 0, w - 6), barTop - 3, 6, BarHeight + 6);
            ctx.DrawRectangle(B("Card"), new Pen(B("InkStrong"), 2), new RoundedRect(marker, 3));
        }

        var ink = C("InkSoft");
        var lo = Text(low.ToString(CultureInfo.InvariantCulture), 11, ink);
        var hi = Text(high.ToString(CultureInfo.InvariantCulture), 11, ink);
        var y = barTop + BarHeight + 4;
        if (q != null)
        {
            string Format(double value) => value.ToString(span >= 100 ? "0.#" : "0.##", CultureInfo.InvariantCulture);
            var legend = Text($"P25 {Format(q.P25)}   ·   P75 {Format(q.P75)}", 10.5, ink);
            if (legend.Width <= w)
            {
                ctx.DrawText(legend, new Point((w - legend.Width) / 2, y));
                if (w < legend.Width + 2 * Math.Max(lo.Width, hi.Width) + 10) return;
            }
        }
        ctx.DrawText(lo, new Point(0, y));
        ctx.DrawText(hi, new Point(w - hi.Width, y));
    }
}
