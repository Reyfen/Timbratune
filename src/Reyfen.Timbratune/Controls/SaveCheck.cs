using Avalonia;
using Avalonia.Media;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Controls;

public sealed class SaveCheck : ThemedControl
{
    public SaveFrame Frame { get; set; }
    public override void Render(DrawingContext dc)
    {
        if (Frame.Circle <= 0) return;
        using var fade = dc.PushOpacity(Frame.Circle);
        dc.DrawEllipse(B("PracticeAccent"), null, new Point(11,11), 11, 11);
        var pen = new Pen(B("PracticeRim"), 2, lineCap: PenLineCap.Round);
        var a = Math.Min(1, Frame.Draw * 3);
        dc.DrawLine(pen, new Point(6,11), new Point(6 + 3.5*a, 11 + 3.5*a));
        var b = (Frame.Draw*3 - 1)/2;
        if (b > 0) dc.DrawLine(pen, new Point(9.5,14.5), new Point(9.5+6.5*b,14.5-7*b));
    }
}
