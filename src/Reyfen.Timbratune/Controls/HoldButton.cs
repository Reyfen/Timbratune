using Avalonia;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Interactivity;
using Avalonia.Threading;

namespace Reyfen.Timbratune.Controls;

/// <summary>Tap to open. Holding, Shift+Space or the accessible context action selects an item.</summary>
public sealed class HoldButton : Button
{
    protected override Type StyleKeyOverride => typeof(Button);
    private readonly DispatcherTimer _delay = new() { Interval = TimeSpan.FromMilliseconds(460) };
    private Point _origin;
    private bool _consume;
    public event Action? Held;

    public HoldButton()
    {
        _delay.Tick += (_, _) => { if (IsPressed) Hold(); else Cancel(); };
        var item = new MenuItem { Header = "Select" };
        item.Click += (_, _) => Held?.Invoke();
        ContextMenu = new ContextMenu { Items = { item } };
        LostFocus += (_, _) => { if (_delay.IsEnabled) Cancel(); };
        DetachedFromVisualTree += (_, _) => Cancel();
        EffectiveViewportChanged += (_, _) => { if (_delay.IsEnabled) Cancel(); };
    }
    private void Hold()
    {
        Cancel();
        Held?.Invoke();
    }
    private void Cancel() { _delay.Stop(); _consume = true; }
    protected override void OnClick()
    {
        if (!_consume) base.OnClick();
        _consume = false;
    }
    protected override void OnKeyDown(KeyEventArgs e)
    {
        if (e.Key == Key.Space && e.KeyModifiers.HasFlag(KeyModifiers.Shift))
        {
            if (!_consume) Hold();
            e.Handled = true;
        }
        else { _consume = false; base.OnKeyDown(e); }
    }
    protected override void OnKeyUp(KeyEventArgs e)
    {
        base.OnKeyUp(e);
        _consume = false;
    }
    protected override void OnPointerPressed(PointerPressedEventArgs e)
    {
        base.OnPointerPressed(e);
        if (!e.GetCurrentPoint(this).Properties.IsLeftButtonPressed) return;
        _origin = e.GetPosition(TopLevel.GetTopLevel(this));
        _consume = false;
        _delay.Start();
    }
    protected override void OnPointerMoved(PointerEventArgs e)
    {
        base.OnPointerMoved(e);
        if (_delay.IsEnabled && ((Vector)(e.GetPosition(TopLevel.GetTopLevel(this)) - _origin)).Length > 9) Cancel();
    }
    protected override void OnPointerReleased(PointerReleasedEventArgs e)
    {
        _delay.Stop();
        base.OnPointerReleased(e);
        _consume = false;
    }
    protected override void OnPointerCaptureLost(PointerCaptureLostEventArgs e)
    {
        if (_delay.IsEnabled) Cancel();
        base.OnPointerCaptureLost(e);
    }

}
