using System.Windows.Input;
using Avalonia;
using Avalonia.Input;
using Avalonia.Media;

namespace Reyfen.Timbratune.Controls;

/// <summary>
/// Rounded-bar waveform with a progress overlay (the wavesurfer look from
/// WaveformPlayer.tsx: bar 2.5, gap 1.6, radius 3). Clicking runs
/// <see cref="SeekCommand"/> with the clicked fraction (0..1).
/// </summary>
public sealed class WaveformView : ThemedControl
{
    public static readonly StyledProperty<float[]?> PeaksProperty =
        AvaloniaProperty.Register<WaveformView, float[]?>(nameof(Peaks));
    public static readonly StyledProperty<double> ProgressProperty =
        AvaloniaProperty.Register<WaveformView, double>(nameof(Progress));
    public static readonly StyledProperty<ICommand?> SeekCommandProperty =
        AvaloniaProperty.Register<WaveformView, ICommand?>(nameof(SeekCommand));

    static WaveformView() => RedrawOn<WaveformView>(PeaksProperty, ProgressProperty);

    public float[]? Peaks { get => GetValue(PeaksProperty); set => SetValue(PeaksProperty, value); }
    public double Progress { get => GetValue(ProgressProperty); set => SetValue(ProgressProperty, value); }
    public ICommand? SeekCommand { get => GetValue(SeekCommandProperty); set => SetValue(SeekCommandProperty, value); }

    private const double H = 44, Bar = 2.5, Gap = 1.6;
    private double? _hoverX;

    public WaveformView()
    {
        Focusable = true;
        KeyDown += (_, e) =>
        {
            var fraction = e.Key switch
            {
                Key.Left => Progress - .05, Key.Right => Progress + .05,
                Key.Home => 0, Key.End => 1, _ => double.NaN
            };
            if (double.IsFinite(fraction)) { Seek(fraction); e.Handled = true; }
        };
        Cursor = new Cursor(StandardCursorType.Hand);
    }

    protected override Size MeasureOverride(Size availableSize) =>
        new(double.IsInfinity(availableSize.Width) ? 300 : availableSize.Width, H);

    protected override void OnPointerMoved(PointerEventArgs e)
    {
        base.OnPointerMoved(e);
        _hoverX = e.GetPosition(this).X;
        if (Bounds.Width > 0 && e.Pointer.Captured == this) Seek(_hoverX.Value / Bounds.Width);
        InvalidateVisual();
    }

    protected override void OnPointerExited(PointerEventArgs e)
    {
        base.OnPointerExited(e);
        _hoverX = null;
        InvalidateVisual();
    }

    protected override void OnPointerPressed(PointerPressedEventArgs e)
    {
        base.OnPointerPressed(e);
        if (Bounds.Width <= 0 || !e.GetCurrentPoint(this).Properties.IsLeftButtonPressed) return;
        var fraction = Math.Clamp(e.GetPosition(this).X / Bounds.Width, 0, 1);
        e.Pointer.Capture(this);
        Seek(fraction);
        e.Handled = true;
    }

    protected override void OnPointerReleased(PointerReleasedEventArgs e)
    {
        base.OnPointerReleased(e);
        if (e.Pointer.Captured != this) return;
        e.Pointer.Capture(null);
        e.Handled = true;
    }

    private void Seek(double fraction)
    {
        fraction = Math.Clamp(fraction, 0, 1);
        if (SeekCommand?.CanExecute(fraction) == true) SeekCommand.Execute(fraction);
    }

    public override void Render(DrawingContext ctx)
    {
        if (!IsOnScreen) return;
        using var perf = Diagnostics.Perf.Measure("render.WaveformView");
        var w = Bounds.Width;
        if (w <= 0) return;
        // Avalonia hit-tests the drawing. Include the gaps between bars, quiet passages
        // and the time before the peaks load so a seek cannot open the card behind it.
        ctx.FillRectangle(Brushes.Transparent, new Rect(Bounds.Size));
        var peaks = Peaks;
        var bars = (int)(w / (Bar + Gap));
        if (peaks == null || peaks.Length == 0) return;
        var wave = B("PracticeWave");
        var progress = B("PracticeTrace");
        var progressX = Math.Clamp(Progress, 0, 1) * w;

        for (var i = 0; i < bars; i++)
        {
            var amp = peaks is { Length: > 0 } ? peaks[(int)((long)i * peaks.Length / bars)] : 0.08f;
            var h = Math.Max(2, amp * 30);
            var x = i * (Bar + Gap);
            var rect = new Rect(x, (H - h) / 2, Bar, h);
            ctx.DrawRectangle(x + Bar <= progressX ? progress : wave, null, new RoundedRect(rect, Math.Min(3, Bar / 2)));
        }

        if (Progress > 0) ctx.FillRectangle(B("WaveCursor"), new Rect(Math.Min(progressX, w - 2), 0, 2, H));
        if (_hoverX is { } hx) ctx.FillRectangle(B("InkFaint", 0.6), new Rect(hx, 0, 1, H));
    }
}
