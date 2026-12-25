using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Media;
using Avalonia.Styling;
using Reyfen.Timbratune.Controls;

namespace Reyfen.Timbratune.Features.PitchMatch;

public partial class PitchMatchView : UserControl
{
    private PitchMatchViewModel? _vm;
    private Button? _holding;
    private bool _sideBySide;
    public PitchMatchView()
    {
        InitializeComponent();
        DataContextChanged += (_, _) =>
        {
            if (_vm != null) { _vm.Changed -= Update; _vm.PropertyChanged -= OnChange; }
            _vm = DataContext as PitchMatchViewModel;
            if (_vm == null) return;
            _vm.Changed += Update;
            _vm.PropertyChanged += OnChange;
            BuildPads();
        };
        SizeChanged += (_, _) => Resize();
        ActualThemeVariantChanged += (_, _) => Paint();
        DetachedFromVisualTree += (_, _) => _vm?.Deactivate();
    }
    private void OnChange(object? sender, System.ComponentModel.PropertyChangedEventArgs e)
    {
        switch (e.PropertyName)
        {
            case nameof(PitchMatchViewModel.Layout): BuildPads(); Update(); break;
            case nameof(PitchMatchViewModel.Held):
            case nameof(PitchMatchViewModel.Target): Paint(); break;
        }
    }

    private void Update() => Trace.InvalidateVisual();
    private void Resize()
    {
        // Keep the trace and the entire keyboard in view together in landscape.
        var side = Bounds.Width >= 590 && Bounds.Height < 375;
        if (_sideBySide != side)
        {
            _sideBySide = side;
            Page.ColumnDefinitions = new ColumnDefinitions(side ? "*,1.18*" : "*");
            Page.RowDefinitions = new RowDefinitions(side ? "*" : "*,Auto");
            Page.ColumnSpacing = side ? 18 : 0;
            Grid.SetRow(KeyboardPane, side ? 0 : 1);
            Grid.SetColumn(KeyboardPane, side ? 1 : 0);
        }
        var padWidth = side ? (Bounds.Width - 18) * 1.18 / 2.18 : Bounds.Width;
        var wide = Bounds.Width > 600;
        var font = wide ? 61 : Math.Clamp((Bounds.Width + 34) * .18, 46, 76);
        var compact = Bounds.Height < 475;
        if (compact) font = Math.Min(44, font);
        Trace.MinHeight = compact ? 83 : 115;
        Trace.Margin = compact ? new Thickness(0, 3) : new Thickness(0, 5);
        Reading.FontSize = font;
        Reading.LineHeight = font * 1.15;
        Note.FontSize = font * .66;
        Target.FontSize = padWidth < 340 ? 12 : 14;
        Range.FontSize = padWidth < 340 ? 11 : 13;
        Page.MinHeight = Bounds.Height;
        foreach (var b in Pads.Children.OfType<Button>())
        {
            b.Height = compact ? 44 : wide ? 50 : 56;
            b.FontSize = Math.Clamp((padWidth + 34) * .04, 14, 17);
        }
    }

    private void BuildPads()
    {
        if (_vm == null) return;
        Pads.Children.Clear();
        var layout = _vm.Layout;
        Pads.ColumnDefinitions = new ColumnDefinitions(string.Join(",", Enumerable.Repeat("*", layout.Columns)));
        for (int r = 0; r < 3; r++)
        for (int c = 0; c < layout.Columns; c++)
        {
            var midi = layout.Midi(r,c);
            var text = PitchMatchViewModel.Note(midi);
            var pad = new Button
            {
                Tag = midi, Classes = { "practice" }, Padding = new Thickness(0), CornerRadius = new CornerRadius(8),
                HorizontalAlignment = Avalonia.Layout.HorizontalAlignment.Stretch,
                HorizontalContentAlignment = Avalonia.Layout.HorizontalAlignment.Stretch,
                VerticalContentAlignment = Avalonia.Layout.VerticalAlignment.Stretch
            };
            var label = new TextBlock { Text = text, HorizontalAlignment = Avalonia.Layout.HorizontalAlignment.Center,
                VerticalAlignment = Avalonia.Layout.VerticalAlignment.Center };
            var line = new Border { Width = 16, CornerRadius = new CornerRadius(4), Margin = new Thickness(0,0,0,5),
                VerticalAlignment = Avalonia.Layout.VerticalAlignment.Bottom };
            pad.Content = new Panel { Children = { label, line } };
            AutomationProperties.SetName(pad, $"Hold {text}, {PitchMatchViewModel.Hertz(midi):0} Hz");
            pad.AddHandler(PointerPressedEvent, (_, e) =>
            {
                if (!e.GetCurrentPoint(pad).Properties.IsLeftButtonPressed || !e.Pointer.IsPrimary) return;
                pad.Focus();
                e.Pointer.Capture(pad);
                Begin(pad, midi);
                e.Handled = true;
            }, Avalonia.Interactivity.RoutingStrategies.Tunnel);
            pad.AddHandler(PointerReleasedEvent, (_, e) =>
            {
                End(pad);
                if (e.Pointer.Captured == pad) e.Pointer.Capture(null);
                e.Handled = true;
            }, Avalonia.Interactivity.RoutingStrategies.Tunnel);
            pad.PointerCaptureLost += (_, _) => End(pad);
            pad.LostFocus += (_, _) => End(pad);
            pad.AddHandler(KeyDownEvent, (_, e) =>
            {
                if (e.Key is Key.Space or Key.Enter) { Begin(pad, midi); e.Handled = true; }
            }, Avalonia.Interactivity.RoutingStrategies.Tunnel);
            pad.AddHandler(KeyUpEvent, (_, e) =>
            {
                if (e.Key is Key.Space or Key.Enter) { End(pad); e.Handled = true; }
            }, Avalonia.Interactivity.RoutingStrategies.Tunnel);
            Grid.SetRow(pad, r);
            Grid.SetColumn(pad, c);
            Pads.Children.Add(pad);
        }
        Resize();
        Paint();
    }

    private void Begin(Button pad, int midi)
    {
        if (_holding == pad && _vm?.Held == true) return;
        _holding = pad;
        _vm?.Hold(midi);
    }
    private void End(Button pad)
    {
        if (_holding != pad) return;
        _holding = null;
        _vm?.Release();
    }

    private void Paint()
    {
        if (_vm == null) return;
        var bright = ActualThemeVariant != ThemeVariant.Dark;
        Color Get(string key) => this.TryFindResource(key + "Color", ActualThemeVariant, out var c) && c is Color color ? color : Colors.Transparent;
        var baseColor = Get(bright ? "PracticeSurface" : "PracticePaper");
        foreach (var pad in Pads.Children.OfType<Button>())
        {
            var midi = (int)pad.Tag!;
            var selected = midi == _vm.Target;
            var held = selected && _vm.Held;
            var zone = Get(PitchMatchViewModel.Zone(midi));
            var amount = bright ? .6 : .24;
            byte Mix(byte a, byte b) => (byte)Math.Round(a * amount + b * (1-amount));
            pad.Background = new SolidColorBrush(selected ? zone : Color.FromRgb(
                Mix(zone.R,baseColor.R), Mix(zone.G,baseColor.G), Mix(zone.B,baseColor.B)));
            pad.Foreground = new SolidColorBrush(selected ? Color.Parse("#221B30") : bright ? Get("PracticeText") : zone);
            pad.BorderThickness = new Thickness(held ? 3 : 0);
            pad.BorderBrush = bright ? Brushes.Black : Brushes.White;
            var content = (Panel)pad.Content!;
            ((TextBlock)content.Children[0]).Foreground = pad.Foreground;
            var line = (Border)content.Children[1];
            line.Background = pad.Foreground;
            line.Height = held ? 5 : 3;
            line.IsVisible = selected;
            AutomationProperties.SetHelpText(pad, selected ? "Target" : "");
        }
    }
}

public sealed class PitchTrace : ThemedControl
{
    // Do not turn a gap or an octave change at a phrase boundary into a pitch glide.
    public static bool CanConnect(double seconds, double from, double to) =>
        seconds is >= .001 and <= .06 && Math.Max(from, to) <= Math.Min(from, to) * Math.Pow(2, 3d/12);

    public override void Render(DrawingContext dc)
    {
        if (DataContext is not PitchMatchViewModel vm || Bounds.Width < 135 || Bounds.Height < 55) return;
        const double left = 40, top = 7;
        double w = Bounds.Width - left - 39, h = Bounds.Height - top - 22;
        var scale = vm.Layout;
        double Y(double hz) => top + scale.Position(hz) * h;
        var area = new Rect(left, top, w, h);
        var target = PitchMatchViewModel.Hertz(vm.Target);
        var muted = C("PracticeMuted");
        void Label(string value, double x, double y, Color color, double font = 11)
        {
            var text = Text(value, font, color);
            dc.DrawText(text, new Point(x - text.Width, y - text.Height / 2));
        }
        // The keyboard sets the viewport, while the voice zones stay at absolute frequencies.
        void Shade(double low, double high, string color, double opacity, string? name = null)
        {
            low = Math.Max(scale.FloorHz, low);
            high = Math.Min(scale.CeilingHz, high);
            if (low >= high) return;
            double y = Y(high), height = Y(low) - y;
            dc.FillRectangle(B(color, opacity), new Rect(left, y, w, height));
            if (name != null && height >= 14)
                Label(name, Bounds.Width-4, y+height/2, C("PracticeText"));
        }
        const double blue = Shared.PracticeMetrics.PitchPadLowerEdge;
        Shade(scale.FloorHz, blue, "PracticeOutside", .24);
        Shade(blue, 145, "ZoneMasc", .24, "masc");
        Shade(145, 165, "ZoneNeutral", .30);
        Shade(165, 260, "ZoneFem", .24, "fem");
        Shade(260, scale.CeilingHz, "PracticeOutside", .24);

        var guide = new Pen(B("PracticeMuted", .15), 1);
        for (int midi = scale.ChartLow + 1; midi < scale.ChartHigh; midi++)
        {
            double y = Y(PitchMatchViewModel.Hertz(midi));
            dc.DrawLine(guide, new Point(left, y), new Point(left+w, y));
        }
        Label(scale.CeilingHz.ToString("0"), left-6, top, muted);
        Label(scale.FloorHz.ToString("0"), left-6, top+h, muted);
        double previousLabel = top;
        void Boundary(double hz)
        {
            var y = Y(hz);
            if (y - previousLabel < 14 || top+h - y < 14) return;
            Label(hz.ToString("0"), left-6, y, muted);
            previousLabel = y;
        }
        Boundary(260);
        Boundary(165);
        Boundary(145);
        Boundary(blue);
        for (int i = 0; i < 3; i++)
        {
            var text = Text(i switch { 0 => "−10 s", 1 => "−5 s", _ => "Now" }, 11, muted);
            dc.DrawText(text, new Point(left + (w - text.Width) * i/2, top+h+5));
        }

        using var clip = dc.PushClip(area);
        var band = h * scale.TargetFraction;
        var level = Y(target);
        dc.FillRectangle(B("PracticeLilac", .42), new Rect(left, level-band/2, w, band));
        var stroke = new Pen(B("PracticeTrace"), 2.4, lineCap:PenLineCap.Round);
        double now = vm.Time, last = -1, lastHz = 0;
        Point? previous = null;
        foreach (var sample in vm.Trace)
        {
            if (!double.IsFinite(sample.Value) || sample.Value <= 0) { previous = null; continue; }
            var point = new Point(left + w * (1 - (now - sample.T)/10), Y(sample.Value));
            if (previous is { } p && CanConnect(sample.T-last, lastHz, sample.Value))
                dc.DrawLine(stroke, p, point);
            lastHz = sample.Value;
            previous = point;
            last = sample.T;
        }
        if (vm.ShowDot && !vm.Held && previous is { } end) dc.DrawEllipse(B("PracticeTrace"), null, end, 4, 4);
    }
}
