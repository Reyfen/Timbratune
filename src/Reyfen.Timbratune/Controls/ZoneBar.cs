using Avalonia;
using Reyfen.Timbratune.Shared;
using Reyfen.Timbratune.Core.Models;
using Avalonia.Media;
using Reyfen.Timbratune.Core.Domain;

namespace Reyfen.Timbratune.Controls;

/// <summary>
/// Port of ZoneBar.tsx: coloured zone segments over [Lo, Hi] with a marker
/// at Value, with zone boundaries and optional scale ends underneath.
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
        var q = Range is { Count: >= 4 } range ? range : null;
        var scale = new DisplayScale(Lo, Hi).IncludeRange(q);
        if (w < 7 || scale.Hi <= scale.Lo) return;
        var zones = Zones ?? [];
        double X(double value) => scale.Position(value) * w;
        var barTop = 3.0;

        using (ctx.PushClip(new RoundedRect(new Rect(0, barTop, w, BarHeight), BarHeight / 2)))
        {
            ctx.FillRectangle(B("LineSoft"), new Rect(0, barTop, w, BarHeight));
            for (int i = 0; i < zones.Count; i++)
            {
                double left = i == 0 ? 0 : X(zones[i].From);
                double right = i == zones.Count - 1 ? w : X(zones[i + 1].From);
                if (right > left)
                    ctx.FillRectangle(new SolidColorBrush(ZoneColor(zones[i].Color)), new Rect(left, barTop, right - left, BarHeight));
            }
            if (ReferenceEquals(zones, Core.Domain.Zones.Pitch) && scale.Lo < PracticeMetrics.PitchPadLowerEdge)
                ctx.FillRectangle(B("PracticeOutside"), new Rect(0, barTop, X(PracticeMetrics.PitchPadLowerEdge), BarHeight));
        }

        if (q != null && q.P75 > q.P25)
        {
            double left = Math.Clamp(X(q.P25), 1, w - 1);
            double right = Math.Clamp(X(q.P75), 1, w - 1);
            var box = new RoundedRect(new Rect(left, barTop - 1, right - left, BarHeight + 2), 3);
            ctx.DrawRectangle(null, new Pen(B("Card"), 3), box);
            ctx.DrawRectangle(null, new Pen(B("InkStrong"), 1.4), box);
        }
        if (Value is { } v)
        {
            var x = X(v);
            var marker = new Rect(Math.Clamp(x - 3, 0, w - 6), barTop - 3, 6, BarHeight + 6);
            ctx.DrawRectangle(B("Card"), new Pen(B("InkStrong"), 2), new RoundedRect(marker, 3));
        }

        var key = (zones, scale, w, Ink: C("InkSoft"));
        if (_labelKey != key)
        {
            _labels = LayoutLabels(zones, scale, w, key.Ink);
            _labelKey = key;
        }
        foreach (var (text, left, fit) in _labels)
        {
            var origin = new Point(left, barTop + BarHeight + 4);
            if (fit == 1) ctx.DrawText(text, origin);
            else // Only when even tightly packed limits exceed the entire bar.
                using (ctx.PushTransform(Matrix.CreateScale(fit, 1) * Matrix.CreateTranslation(origin.X, origin.Y)))
                    ctx.DrawText(text, default);
        }
    }

    private (IReadOnlyList<Zone>, DisplayScale, double, Color) _labelKey;
    private (FormattedText Text, double Left, double Fit)[] _labels = [];

    private (FormattedText, double, double)[] LayoutLabels(IReadOnlyList<Zone> zones, DisplayScale scale,
        double width, Color ink)
    {
        FormattedText Shape(double value) => Text(PracticeMetrics.LimitNumber(value), 11, ink);
        return ZoneLabels.Place(zones, scale, width, v => Shape(v).Width).Select(label =>
        {
            var text = Shape(label.Value);
            return (text, label.Left, label.Width / text.Width);
        }).ToArray();
    }
}
