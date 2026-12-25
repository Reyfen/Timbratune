using Avalonia;
using Avalonia.Controls.Primitives;
using Avalonia.Media;

namespace Reyfen.Timbratune.Controls;

/// <summary>24-unit outline glyphs from the approved practice reference.</summary>
public sealed class PracticeIcon : TemplatedControl
{
    private static readonly Dictionary<string, string> Paths = new()
    {
        ["full"] = "M3 3h18v18H3z M6 7h8 M6 11h12 M6 16h1m3-2v4m3-5v6m3-4v2m2-1h.1",
        ["medium"] = "M3 4h18v16H3z M6 8h8 M6 12h12 M6 16h12",
        ["mini"] = "M3 3h18v4H3z M3 10h18v4H3z M3 17h18v4H3z",
        ["download"] = "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
        ["sun"] = "M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0",
        ["moon"] = "M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z",
        ["device"] = "M8 2h8a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2ZM10.5 18.5h3",
        ["share"] = "M12 15V2m-5 5 5-5 5 5M5 10H3v11h18V10h-2",
        ["trash"] = "M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7",
        ["wave"] = "M2 10v4m4-8v12m4-15v18m4-13v8m4-11v14m4-9v4",
        ["gear"] = "M9 4l.6-2h4.8l.6 2 2 1.2 2.2-.5 2.4 4.1-1.6 1.6v3.2l1.6 1.6-2.4 4.1-2.2-.5-2 1.2-.6 2H9.6L9 20l-2-1.2-2.2.5-2.4-4.1L4 13.6v-3.2L2.4 8.8l2.4-4.1 2.2.5Z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
        ["analysis"] = "M3 3v17h18M7 14l4-5 4 3 6-7",
        ["pitch"] = "M9 18V5l11-2v13M9 18a3.5 2.7 0 1 1-7 0 3.5 2.7 0 1 1 7 0M20 16a3.5 2.7 0 1 1-7 0 3.5 2.7 0 1 1 7 0",
        ["read"] = "M12 6C8 3 5 3 2 4v15c4-1 6-1 10 1 4-2 6-2 10-1V4c-3-1-6-1-10 2v14",
        ["left"] = "M15 5l-7 7 7 7",
        ["right"] = "M9 5l7 7-7 7",
        ["down"] = "M5 9l7 7 7-7",
        ["up"] = "M5 15l7-7 7 7",
        ["play"] = "M6 4l13 8-13 8Z",
        ["pause"] = "M8 5v14m8-14v14",
        ["stop"] = "M5 5h14v14H5Z",
        ["mic"] = "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 11v1a7 7 0 0 0 14 0v-1M12 19v3",
        ["sound"] = "M3 9h4l5-4v14l-5-4H3ZM16 9q3 3 0 6M19 6q6 6 0 12",
        ["edit"] = "M4 16L16 4q2-2 4 0t0 4L8 20l-5 1ZM14 6l4 4",
        ["plus"] = "M5 12h14M12 5v14",
        ["check"] = "M4 12l5 5L20 6",
        ["close"] = "M5 5l14 14M5 19L19 5",
        ["library"] = "M3 4v16M7 4v16M11 4v16M15 4l6 15",
    };

    public static readonly StyledProperty<string> GlyphProperty =
        AvaloniaProperty.Register<PracticeIcon, string>(nameof(Glyph), "");
    public string Glyph { get => GetValue(GlyphProperty); set => SetValue(GlyphProperty, value); }

    static PracticeIcon() => AffectsRender<PracticeIcon>(GlyphProperty, ForegroundProperty);
    private string? _key;
    private Geometry? _geometry;
    public PracticeIcon() { Width = Height = 21; IsHitTestVisible = false; }

    public override void Render(DrawingContext context)
    {
        if (Glyph != _key)
        {
            _geometry = Paths.TryGetValue(Glyph, out var path) ? StreamGeometry.Parse(path) : null;
            _key = Glyph;
        }
        if (_geometry == null) return;
        using (context.PushTransform(Matrix.CreateScale(Bounds.Width / 24, Bounds.Height / 24)))
            context.DrawGeometry(Glyph is "play" or "stop" ? Foreground : null,
                new Pen(Foreground, 1.85, lineCap: PenLineCap.Round, lineJoin: PenLineJoin.Round), _geometry);
    }
}
