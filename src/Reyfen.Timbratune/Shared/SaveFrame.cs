namespace Reyfen.Timbratune.Shared;

/// <summary>One monotonic clock starting at the committed take, shared by both cues.</summary>
public readonly record struct SaveFrame(double Draw, double Circle, double Indent, double Dot, double Highlight, bool ShowDot)
{
    public static SaveFrame At(double ms, bool reduced = false)
    {
        if (reduced) return new(1, 0, 0, 1, 0, true);
        double Ramp(double start, double length) => Math.Clamp((ms - start) / length, 0, 1);
        return new(Ramp(120,270), Ramp(0,240) * (1 - Ramp(1300,380)), 1 - Ramp(1680,320),
            Ramp(1300,240), Ramp(1300,500) * (1 - Ramp(2400,900)), ms >= 1300);
    }
}
