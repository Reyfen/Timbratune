using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Documents;
using Avalonia.Controls.Embedding;
using Avalonia.Headless;
using Avalonia.Markup.Xaml.Styling;
using Avalonia.Themes.Fluent;
using Reyfen.Timbratune.Core.Analysis.Metrics.Resonance;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Features.TakeDetails;

namespace Reyfen.Timbratune.Tests;

// A headless session owns Avalonia's dispatcher. Other tests create playback timers.
[CollectionDefinition("Headless Avalonia", DisableParallelization = true)]
public sealed class HeadlessAvaloniaCollection;

[Collection("Headless Avalonia")]
public sealed class CardReadingTests
{
    public static AppBuilder BuildAvaloniaApp() => AppBuilder.Configure<Application>().UseSkia()
        .UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false }).WithInterFont();

    [Theory]
    [InlineData(232, 3)]
    [InlineData(262, 2)]
    [InlineData(334, 2)]
    [InlineData(526, 1)]
    [InlineData(1072, 1)]
    public async Task FormantsWrapAsAGroupAndStayStableWhileValuesChange(int width, int lines)
    {
        using var session = HeadlessUnitTestSession.StartNew(typeof(CardReadingTests));
        await session.Dispatch(() =>
        {
            var gauge = new GaugeViewModel("F2", "", ResonanceModule.F2, default, null!, "Compare");
            var row = new CardReading { DataContext = gauge };
            using var root = Attach(row, width);
            var speech = new SpeechSummary();
            double? height = null;
            foreach (var value in new[] { 1, 1410.678, 88, 2888.88, 9 })
            {
                speech.Ranges["f2"] = new(value - .5, value, value + .5, 4);
                gauge.Update(new Recording(), speech);
                Layout(row, width);
                Assert.Equal(height ??= row.Bounds.Height, row.Bounds.Height);
                var parts = row.Children.OfType<TextBlock>().ToArray();
                Assert.Equal(Math.Round(value, 2).ToString("F2", CultureInfo.InvariantCulture) + " Hz", Text(parts[0]));
                Assert.Equal("P25 " + Math.Round(value - .5, 2).ToString("F2", CultureInfo.InvariantCulture) + " Hz", Text(parts[1]));
                Assert.Equal("P75 " + Math.Round(value + .5, 2).ToString("F2", CultureInfo.InvariantCulture) + " Hz", Text(parts[2]));
                Assert.Equal(gauge.Percentiles.Description, ToolTip.GetTip(row));
                var dots = row.Children.OfType<Border>().ToArray();
                CheckBreak(parts[0], dots[0], parts[1], lines > 1);
                CheckBreak(parts[1], dots[1], parts[2], lines > 2);
            }
        }, CancellationToken.None);
    }

    [Fact]
    public async Task NegativeWeightClearsBothPartsAndDotsBelowFourReadings()
    {
        using var session = HeadlessUnitTestSession.StartNew(typeof(CardReadingTests));
        await session.Dispatch(() =>
        {
            var card = new StatCardViewModel(WeightModule.Perceived, default, null!, "Compare");
            var row = new CardReading { DataContext = card };
            using var root = Attach(row, 526);
            var take = new Recording { Weight = new Weight { Score = 4 } };
            var speech = new SpeechSummary();
            speech.Ranges["perceived_weight"] = new(3, 4, 5, 4);
            card.Update(take, speech);
            Layout(row, 526);
            Assert.Equal(new[] { "-12.83 dB", "P25 " + "-14.92 dB",
                "P75 " + "-10.74 dB" }, row.Children.OfType<TextBlock>().Select(Text));
            Assert.All(row.Children.OfType<Border>(), b => Assert.True(b.Bounds.Width > 0));

            speech.Ranges["perceived_weight"] = new(3, 4, 5, 3);
            card.Update(take, speech);
            Layout(row, 526);
            var only = Assert.Single(row.Children.OfType<TextBlock>(), t => t.IsVisible);
            Assert.Equal("-12.83 dB", Text(only));
            Assert.Equal(only.Bounds.Height, row.Bounds.Height);
            Assert.All(row.Children.OfType<Border>(), b => Assert.Equal(0, b.Bounds.Width));
            Assert.Null(ToolTip.GetTip(row));
        }, CancellationToken.None);
    }

    private static string Text(TextBlock part) => string.Concat(part.Inlines!.OfType<Run>().Select(r => r.Text));

    private static void CheckBreak(TextBlock left, Border dot, TextBlock right, bool wraps)
    {
        if (wraps)
        {
            Assert.Equal(0, dot.Bounds.Width);
            Assert.Equal(0, right.Bounds.X);
            Assert.True(right.Bounds.Top >= left.Bounds.Bottom);
        }
        else
        {
            Assert.True(dot.Bounds.Width > 0);
            Assert.True(dot.Bounds.Left - left.Bounds.Right >= 10);
            Assert.True(right.Bounds.Left - dot.Bounds.Right >= 10);
            Assert.InRange(Math.Abs(left.Bounds.Y + left.TextLayout.Baseline
                - right.Bounds.Y - right.TextLayout.Baseline), 0, 1);
        }
    }

    private static void Layout(CardReading row, int width)
    {
        Avalonia.Threading.Dispatcher.UIThread.RunJobs();
        row.Measure(new Size(width, double.PositiveInfinity));
        row.Arrange(new Rect(0, 0, width, row.DesiredSize.Height));
        foreach (var part in row.Children.OfType<TextBlock>().Where(t => t.IsVisible))
        {
            Assert.Single(part.TextLayout.TextLines);
            Assert.True(part.TextLayout.Width <= part.Bounds.Width + 1);
            Assert.True(row.Bounds.Contains(part.Bounds));
        }
    }

    private static EmbeddableControlRoot Attach(CardReading row, int width)
    {
        var app = Application.Current!;
        var uri = new Uri("avares://Reyfen.Timbratune/Themes/");
        app.Resources.MergedDictionaries.Add(new ResourceInclude(uri) { Source = new Uri(uri, "Palette.axaml") });
        app.Styles.Add(new FluentTheme());
        app.Styles.Add(new StyleInclude(uri) { Source = new Uri(uri, "Styles.axaml") });
        var root = new EmbeddableControlRoot(new Surface(width)) { Content = row };
        root.Prepare();
        return root;
    }

    private sealed class Surface : Avalonia.Controls.Embedding.Offscreen.OffscreenTopLevelImplBase
    {
        public Surface(int width) => ClientSize = new Size(width, 200);
        public override Avalonia.Platform.Surfaces.IPlatformRenderSurface[] Surfaces => [];
        public override Avalonia.Input.IMouseDevice MouseDevice => null!;
    }
}
