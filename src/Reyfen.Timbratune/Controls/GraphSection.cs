using Avalonia;
using Avalonia.Controls;
using Avalonia.VisualTree;

namespace Reyfen.Timbratune.Controls;

/// <summary>Size the entire section by the space left for its first four cards on initial view.</summary>
public sealed class GraphSection : StackPanel
{
    public static readonly StyledProperty<Control?> FirstCardsProperty =
        AvaloniaProperty.Register<GraphSection, Control?>(nameof(FirstCards));

    public Control? FirstCards
    {
        get => GetValue(FirstCardsProperty);
        set => SetValue(FirstCardsProperty, value);
    }

    private ScrollViewer? _page;
    public double LargeCardHeight { get; set; } = 312;

    public static bool FitsLarge(double width, double viewportHeight, double firstCardTop, double cardHeight)
    {
        const double gap = 12;
        bool paired = width >= 2 * 340 + gap;
        int rows = paired ? 2 : 4;
        double available = viewportHeight - firstCardTop - (rows - 1) * gap;
        return available >= rows * cardHeight * (paired ? .75 : .85);
    }

    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e);
        _page = this.FindAncestorOfType<ScrollViewer>();
        // Wrapping a label or expanding the take picker can move the cards without
        // changing either the window size or the size of this section.
        LayoutUpdated += UpdateTier;
    }

    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e)
    {
        LayoutUpdated -= UpdateTier;
        _page = null;
        base.OnDetachedFromVisualTree(e);
    }

    private void UpdateTier(object? sender, EventArgs e)
    {
        if (_page?.Content is not Control pageBody || _page.Viewport.Height <= 0 ||
            FirstCards is not { IsEffectivelyVisible: true } cards || cards.Bounds.Width <= 0) return;

        // Measure inside the scrolling content. Its outer margin is above the first
        // heading, and its moving position in the viewport must never affect the tier.
        if (cards.TranslatePoint(default, pageBody) is not { } position) return;
        double top = pageBody.Margin.Top + position.Y;
        bool compact = !FitsLarge(cards.Bounds.Width, _page.Viewport.Height, top, LargeCardHeight);
        Classes.Set("compact", compact);
    }
}
