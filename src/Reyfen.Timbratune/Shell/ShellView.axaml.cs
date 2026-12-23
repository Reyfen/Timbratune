using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Platform;
using Avalonia.Interactivity;

namespace Reyfen.Timbratune.Shell;

public partial class ShellView : UserControl
{
    private TopLevel? _topLevel;
    private IInsetsManager? _insets;

    public ShellView() => InitializeComponent();

    // Android's back button / gesture closes what is open over the page, like Esc.
    // (The view can move to a new TopLevel when the Activity is re-created.)
    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e);
        _topLevel = TopLevel.GetTopLevel(this);
        if (_topLevel is not null) _topLevel.BackRequested += OnBackRequested;
        if (OperatingSystem.IsAndroid() && _topLevel?.InsetsManager is { } insets)
        {
            _insets = insets;
            insets.DisplayEdgeToEdgePreference = true;
            _insets.SafeAreaChanged += OnSafeAreaChanged;
            SafeContent.Margin = insets.SafeAreaPadding;
        }
    }

    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e)
    {
        if (_topLevel is not null) _topLevel.BackRequested -= OnBackRequested;
        if (_insets is not null) _insets.SafeAreaChanged -= OnSafeAreaChanged;
        _insets = null;
        _topLevel = null;
        base.OnDetachedFromVisualTree(e);
    }

    protected override void OnSizeChanged(SizeChangedEventArgs e)
    {
        base.OnSizeChanged(e);
        // The first Android insets event can precede the surface's display scale.
        // Query the current logical padding once the shell has its actual dimensions.
        if (_insets is not null) SafeContent.Margin = _insets.SafeAreaPadding;
    }

    private void OnSafeAreaChanged(object? sender, SafeAreaChangedArgs e) =>
        SafeContent.Margin = e.SafeAreaPadding;

    private void OnPageScroll(object? sender, ScrollChangedEventArgs e)
    {
        if (OperatingSystem.IsAndroid() && ReferenceEquals(sender, e.Source) && Math.Abs(e.OffsetDelta.Y) >= 1)
            Controls.LineEasing.PageMoved();
    }

    private void OnBackRequested(object? sender, RoutedEventArgs e)
    {
        if (DataContext is not ShellViewModel vm || !vm.Overlays.IsOpen) return;
        vm.CloseOverlayCommand.Execute(null);
        e.Handled = true;
    }
}
