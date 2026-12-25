using Avalonia;
using Avalonia.Controls;
using Avalonia.Threading;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Features.Read;

public partial class ReadView : UserControl
{
    private ReadViewModel? _vm;
    private int _anchor;
    private bool _restoring;
    public ReadView()
    {
        InitializeComponent();
        DataContextChanged += (_, _) =>
        {
            if (_vm != null) { _vm.PropertyChanged -= Change; _vm.ResetPosition -= Reset; }
            _vm = DataContext as ReadViewModel;
            if (_vm == null) return;
            _vm.PropertyChanged += Change;
            _vm.ResetPosition += Reset;
            Reflow();
        };
        SizeChanged += (_, e) => { if (e.WidthChanged && e.NewSize.Width > 0) Reflow(); };
        Scroll.ScrollChanged += (_, e) =>
        {
            if (_restoring || !IsEffectivelyVisible || Math.Abs(e.OffsetDelta.Y) < .1) return;
            var y = Scroll.Offset.Y - Body.Bounds.Y;
            _anchor = y < 0 ? 0 : Body.TextLayout.HitTestPoint(new Point(1, y + 1)).TextPosition;
        };
    }
    private void Reset() { _anchor = 0; Scroll.Offset = default; }
    private void Change(object? sender, System.ComponentModel.PropertyChangedEventArgs e)
    {
        if (e.PropertyName == nameof(ReadViewModel.Step)) Reflow();
        if (e.PropertyName is nameof(ReadViewModel.Live) or nameof(ReadViewModel.Sizing)) Restore();
    }
    private void Reflow()
    {
        if (_vm == null) return;
        var size = ReadViewModel.Sizes[Math.Clamp(_vm.Step, 0, 6)];
        PassagePanel.Margin = Bounds.Width > 600 ? new Thickness(25,4,25,14) : new Thickness(4,4,10,12);
        Title.FontSize = size * 1.22;
        Title.LineHeight = Title.FontSize * 1.25;
        Title.Margin = new Thickness(0,0,0,size * .8);
        Body.FontSize = size;
        Body.LineHeight = size * (Bounds.Width <= 340 ? 1.45 : 1.55);
        Restore();
    }
    private void Restore()
    {
        _restoring = true;
        Dispatcher.UIThread.Post(() =>
        {
            if (_anchor > 0 && Body.Text is { } text && text.Length >= _anchor)
                Scroll.Offset = new Vector(0, Body.Bounds.Y + Body.TextLayout.HitTestTextPosition(_anchor).Y);
            _restoring = false;
        }, DispatcherPriority.Loaded);
    }

    public void ShowFeedback(SaveFrame frame)
    {
        Check.Frame = frame;
        Check.InvalidateVisual();
        Confirmation.Margin = new Thickness(30 * frame.Indent, 0, 0, 0);
    }
}

/// <summary>Draw the reference track over the native slider, retaining input and accessibility.</summary>
public sealed class SizeRail : Controls.ThemedControl
{
    public static readonly StyledProperty<int> StepProperty = AvaloniaProperty.Register<SizeRail,int>(nameof(Step));
    public static readonly StyledProperty<bool> FocusedProperty = AvaloniaProperty.Register<SizeRail,bool>(nameof(Focused));
    public int Step { get => GetValue(StepProperty); set => SetValue(StepProperty,value); }
    public bool Focused { get => GetValue(FocusedProperty); set => SetValue(FocusedProperty,value); }
    static SizeRail() => RedrawOn<SizeRail>(StepProperty, FocusedProperty);
    public override void Render(Avalonia.Media.DrawingContext dc)
    {
        double width = Bounds.Width-22;
        if (width <= 0) return;
        var pink = B("ZoneFem");
        var rule = B("PracticeRule");
        var center = new Point(11+width*Step/6,22);
        dc.DrawRectangle(rule,null,new Rect(0,19.5,Bounds.Width,5),2.5,2.5);
        dc.DrawRectangle(pink,null,new Rect(0,19.5,center.X,5),2.5,2.5);
        for (int i=0;i<7;i++) dc.DrawEllipse(i==Step ? pink : rule,null,new Point(11+width*i/6,42),2,2);
        dc.DrawEllipse(pink, new Avalonia.Media.Pen(B("PracticeSurface"),2),center,10,10);
        if (Focused) dc.DrawEllipse(null,new Avalonia.Media.Pen(B("PracticeAccent"),1),center,13,13);
    }
}
