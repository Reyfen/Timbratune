using Avalonia;
using Avalonia.Media;
using Avalonia.Threading;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Controls;

/// <summary>Four independently updated readings. Only the two quartile markers ease.</summary>
public sealed class ReadStrip : ThemedControl
{
    public static readonly StyledProperty<MeterReading[]?> MetersProperty =
        AvaloniaProperty.Register<ReadStrip, MeterReading[]?>(nameof(Meters));
    public MeterReading[]? Meters { get => GetValue(MetersProperty); set => SetValue(MetersProperty, value); }
    private readonly double[] _positions = new double[8], _targets = new double[8];
    private readonly DispatcherTimer _ease = new() { Interval = TimeSpan.FromMilliseconds(30) };

    public ReadStrip()
    {
        Array.Fill(_positions, .5);
        _ease.Tick += (_, _) =>
        {
            bool moving = false;
            for (int i = 0; i < 8; i++)
            {
                var delta = _targets[i] - _positions[i];
                moving |= Math.Abs(delta) > .001;
                _positions[i] += Math.Abs(delta) > .001 ? .25 * delta : delta;
            }
            InvalidateVisual();
            if (!moving || !IsEffectivelyVisible) _ease.Stop();
        };
        DetachedFromVisualTree += (_, _) => _ease.Stop();
    }
    protected override void OnPropertyChanged(AvaloniaPropertyChangedEventArgs change)
    {
        base.OnPropertyChanged(change);
        if (change.Property != MetersProperty || Meters is not { Length: 4 } data) return;
        for (int i = 0; i < 4; i++)
        {
            var scale = data[i].Scale ?? PracticeMetrics.Scale(i);
            _targets[2*i] = data[i].Q1 is double q1 ? scale.Position(q1) : .5;
            _targets[2*i+1] = data[i].Q3 is double q3 ? scale.Position(q3) : .5;
            // Never ease from coordinates on a different axis.
            if (data[i].Q1 == null || change.OldValue is not MeterReading[] { Length: 4 } old || old[i].Scale != data[i].Scale)
            {
                _positions[2*i] = _targets[2*i];
                _positions[2*i+1] = _targets[2*i+1];
            }
        }
        if (Motion.Reduced)
        {
            _ease.Stop();
            _targets.CopyTo(_positions, 0);
        }
        else _ease.Start();
        InvalidateVisual();
    }

    public override void Render(DrawingContext dc)
    {
        if (Meters is not { Length: 4 } data || Bounds.Width < 80) return;
        dc.DrawRectangle(B("PracticeMeter"), null, new Rect(Bounds.Size), 17, 17);
        var width = (Bounds.Width - 6) / 4;
        for (var i = 0; i < 4; i++)
        {
            double mid = 3 + width * (i + .5);
            if (i > 0) dc.FillRectangle(B("PracticeRule"), new Rect(mid - width/2, 13, 1, 59));
            var label = Text(PracticeMetrics.Names[i], width < 82 ? 11 : 12, C("PracticeMuted"));
            dc.DrawText(label, new Point(mid - label.Width/2, 10));
            var m = data[i];
            var scale = m.Scale ?? PracticeMetrics.Scale(i);
            var formatted = m.Current?.ToString(i switch { 0 or 1 => "0.0", _ => "0" }) ?? "—";
            var number = Text(formatted, Math.Clamp(Bounds.Width * .044, 14, 19), C("PracticeText"), FontWeight.SemiBold);
            var unit = Text(PracticeMetrics.Suffix(i), width < 82 ? 10 : 11, C("PracticeMuted"));
            if (number.Width + unit.Width > width - 5)
            {
                double size = Math.Clamp(Bounds.Width * .044, 14, 19);
                double fit = Math.Max(9, size * (width - 5 - unit.Width) / Math.Max(number.Width, 1));
                number = Text(formatted, fit, C("PracticeText"), FontWeight.SemiBold);
            }
            double start = mid - (number.Width + unit.Width)/2;
            dc.DrawText(number, new Point(start, 48 - number.Height));
            dc.DrawText(unit, new Point(start + number.Width, 47 - unit.Height));
            double w = (width - (width < 82 ? 6 : 12)) * .90, left = mid - w/2;
            using var offset = dc.PushTransform(Matrix.CreateTranslation(left, 51));
            var mark = B("PracticeMarker", m.Q1 == null ? .35 : 1);
            // Clip the opposite half away, leaving 1.6 units of daylight on either side.
            using (dc.PushClip(new Rect(-4, 15.6, w+8, 4)))
                dc.DrawEllipse(mark, null, new Point(w*_positions[2*i], 15.6), 3, 3);
            using (dc.PushClip(new Rect(-4, 3.4, w+8, 4)))
                dc.DrawEllipse(mark, null, new Point(w*_positions[2*i+1], 7.4), 3, 3);
            using (dc.PushClip(new RoundedRect(new Rect(0, 9, w, 5), 2.5)))
            {
                double x = 0;
                for (int z = 0; z < 3; z++)
                {
                    double end = z == 2 ? w : w * scale.Position(z == 0 ? PracticeMetrics.First[i] : PracticeMetrics.Second[i]);
                    dc.FillRectangle(B(PracticeMetrics.Color(i,z)), new Rect(x, 9, end-x, 5));
                    x = end;
                }
                if (i == 2) dc.FillRectangle(B("PracticeOutside"), new Rect(0, 9, w * scale.Position(Shared.PracticeMetrics.PitchPadLowerEdge), 5));
            }
            var dot = new Point(w * (m.Current is double x0 ? scale.Position(x0) : .5), 11.5);
            dc.DrawEllipse(B("PracticeRim"), null, dot, 5.85, 5.85);
            dc.DrawEllipse(B("PracticeMarker", m.Current == null ? .5 : 1), null, dot, 4.25, 4.25);
        }
    }
}
