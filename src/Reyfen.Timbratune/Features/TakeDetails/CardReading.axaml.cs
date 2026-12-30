using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;

namespace Reyfen.Timbratune.Features.TakeDetails;

/// <summary>Keep each reading intact, moving both percentiles together whenever possible.</summary>
public partial class CardReading : Panel
{
    private const double Dot = 3;
    private const double Gap = 12;
    private const double Separator = Gap + Dot + Gap;
    private const double LineGap = 4;

    private enum Layout { MedianOnly, Inline, Grouped, Stacked }
    private Layout _layout;

    public CardReading() => InitializeComponent();

    protected override Size MeasureOverride(Size availableSize)
    {
        foreach (var child in Children) child.Measure(Size.Infinity);
        var median = Median.DesiredSize;
        if (DataContext is not ICardReading { Percentiles.Sample: { } sample } reading)
        {
            _layout = Layout.MedianOnly;
            return median;
        }

        // Use the active font and metric precision, even when today's reading is just "1".
        // Still leave room for an unusually large reading outside the expected range.
        var suffix = " " + reading.Unit;
        var main = MeasureSample(Median, sample + suffix);
        main.SetFontSize(Unit.FontSize, sample.Length, suffix.Length);
        main.SetFontWeight(Unit.FontWeight, sample.Length, suffix.Length);
        var part = MeasureSample(Lower, "P25 " + sample + suffix);
        part.SetFontSize(12, 0, 4);
        double medianWidth = Math.Max(median.Width, Math.Ceiling(main.Width));
        double partWidth = Math.Max(Math.Max(Lower.DesiredSize.Width, Upper.DesiredSize.Width), Math.Ceiling(part.Width));
        double groupWidth = 2 * partWidth + Separator;
        double fullWidth = medianWidth + Separator + groupWidth;
        double rowHeight = Math.Max(Lower.DesiredSize.Height, Upper.DesiredSize.Height);

        if (fullWidth <= availableSize.Width)
        {
            _layout = Layout.Inline;
            return new Size(fullWidth, median.Height);
        }
        if (groupWidth <= availableSize.Width)
        {
            _layout = Layout.Grouped;
            return new Size(Math.Max(medianWidth, groupWidth), median.Height + LineGap + rowHeight);
        }
        _layout = Layout.Stacked;
        return new Size(Math.Max(medianWidth, partWidth), median.Height + 2 * (LineGap + rowHeight));
    }

    private static FormattedText MeasureSample(TextBlock block, string text)
    {
        var sample = new FormattedText(text, CultureInfo.CurrentCulture, FlowDirection.LeftToRight,
            new Typeface(block.FontFamily, block.FontStyle, block.FontWeight), block.FontSize, block.Foreground);
        sample.SetFontFeatures(block.FontFeatures);
        return sample;
    }

    protected override Size ArrangeOverride(Size finalSize)
    {
        Median.Arrange(new Rect(Median.DesiredSize));
        bool inline = _layout == Layout.Inline;
        bool paired = inline || _layout == Layout.Grouped;
        double y = inline ? Math.Round(Median.TextLayout.Baseline - Lower.TextLayout.Baseline)
            : Median.Bounds.Height + LineGap;
        double x = inline ? Median.Bounds.Right + Separator : 0;
        Lower.Arrange(new Rect(new Point(x, y), Lower.DesiredSize));
        Upper.Arrange(new Rect(paired ? new Point(Lower.Bounds.Right + Separator, y)
            : new Point(0, Lower.Bounds.Bottom + LineGap), Upper.DesiredSize));

        // A dot belongs only between two readings on the same baseline.
        double dotTop = paired ? y + Lower.TextLayout.Baseline - Lower.FontSize * .36 - Dot / 2 : 0;
        FirstDot.Arrange(inline ? new Rect(Median.Bounds.Right + Gap, dotTop, Dot, Dot) : default);
        SecondDot.Arrange(paired ? new Rect(Lower.Bounds.Right + Gap, dotTop, Dot, Dot) : default);
        return finalSize;
    }
}
