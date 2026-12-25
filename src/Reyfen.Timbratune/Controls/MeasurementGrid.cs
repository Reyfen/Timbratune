using Avalonia;
using Avalonia.Media;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Controls;

/// <summary>Full-card coordinates. There is deliberately no parent inset.</summary>
public sealed class MeasurementGrid : ThemedControl
{
    public static readonly StyledProperty<double?[]?> ReadingsProperty =
        AvaloniaProperty.Register<MeasurementGrid, double?[]?>(nameof(Readings));
    public double?[]? Readings { get => GetValue(ReadingsProperty); set => SetValue(ReadingsProperty, value); }
    static MeasurementGrid() => RedrawOn<MeasurementGrid>(ReadingsProperty);

    public static (double[] Lines, double[] Starts) GeometryFor(double width)
    {
        var k = (width - 3) / 402;
        return ([114*k, 201*k+1, 288*k+2], [33*k, 126*k+1, 212*k+2, 300*k+3]);
    }

    public override void Render(DrawingContext dc)
    {
        var width = Bounds.Width;
        if (width < 32) return;
        var (lines, starts) = GeometryFor(width);
        double scale = Avalonia.Controls.TopLevel.GetTopLevel(this)?.RenderScaling ?? 1;
        double Snap(double x) => Math.Round(x * scale) / scale;
        foreach (var x in lines) dc.FillRectangle(B("PracticeDivider"), new Rect(Snap(x), 12, 1, 46));
        var pad = width <= 312 ? 3 : width <= 345 ? 4 : width <= 390 ? 6 : 8;
        var font = width <= 345 ? 11 : width <= 390 ? 11.5 : 12;
        for (int i = 0; i < 4; i++)
        {
            double x = Snap(starts[i]);
            double room = (i == 3 ? width : lines[i]) - x - 2;
            var raw = Readings?.ElementAtOrDefault(i);
            var zone = raw.HasValue ? PracticeMetrics.Zone(i, raw.Value) : -1;
            var caption = zone >= 0 ? PracticeMetrics.Labels[i][zone] : "No data";
            FormattedText Fit(string text, double space, Color ink, FontWeight weight = FontWeight.Normal)
            {
                var run = Text(text, font, ink, weight);
                return run.Width <= space ? run : Text(text, Math.Max(8, font * space / run.Width), ink, weight);
            }
            var badge = Fit(caption, room - 2 * pad, Color.Parse("#37163B"), FontWeight.Bold);
            var background = B(zone < 0 ? "PracticeOutside" : PracticeMetrics.Color(i, zone));
            dc.DrawRectangle(background, null, new Rect(x, 23, badge.Width + 2 * pad, 24), 12, 12);
            dc.DrawText(badge, new Point(x + pad, 35 - badge.Height / 2));
            var label = Fit(PracticeMetrics.Names[i], room, C("PracticeMuted"));
            dc.DrawText(label, new Point(x, 9 - label.Height / 2));
            var value = Fit(Zones.Fmt(raw, " " + PracticeMetrics.Units[i]), room, C("PracticeText"));
            dc.DrawText(value, new Point(x, 61 - value.Height / 2));
        }
    }
}
