using Avalonia;
using Avalonia.Media;
using Avalonia.Styling;
using Avalonia.Layout;
using Avalonia.Input;
using Avalonia.Threading;
using Reyfen.Timbratune.Shared.Navigation;
using Avalonia.Controls;
using Avalonia.Controls.Platform;
using Avalonia.Interactivity;

namespace Reyfen.Timbratune.Shell;

public partial class ShellView : UserControl
{
    private TopLevel? _topLevel;
    private bool _suspended;
    private void Suspend(object? sender, EventArgs e) { _suspended = true; _vm?.Pitch.Deactivate(); }
    // Desktop: Pitch match keeps listening behind other windows. Only a held reference tone ends,
    // because its key or button release would go to the other window.
    private void WindowLeft(object? sender, EventArgs e) => _vm?.Pitch.Release();
    private void WindowEntered(object? sender, EventArgs e)
    {
        _vm?.Pitch.RecoverMicrophone();
        Resume(sender, e);
    }
    private void Resume(object? sender, EventArgs e)
    {
        if (Shared.Motion.DesktopPreference is { } preference) Shared.Motion.Reduced = preference();
        _suspended = false;
        UpdatePage();
    }
    private IInsetsManager? _insets;

    private ShellViewModel? _vm;
    private readonly Dictionary<object, (Control View, IInputElement? Focus)> _layers = new();
    private bool? _wide;
    private readonly Button[] _tabs;
    private readonly StackPanel[] _stacks;
    public ShellView()
    {
        InitializeComponent();
        _cue.Tick += (_, _) => Feedback();
        _tabs = [Tab0, Tab1, Tab2];
        _stacks = [TabStack0, TabStack1, TabStack2];
        DataContextChanged += (_, _) => Connect(DataContext as ShellViewModel);
        ActualThemeVariantChanged += (_, _) => ThemeIcon();
        SafeContent.SizeChanged += (_, _) => SizeLayout();
    }

    private void Connect(ShellViewModel? next)
    {
        if (_vm is { } old)
        {
            old.FeedbackChanged -= Feedback;
            old.Navigation.PropertyChanged -= StateChanged;
            old.PropertyChanged -= StateChanged;
            old.Overlays.Changed -= UpdateOverlays;
        }
        _vm = next;
        if (next == null) return;
        next.FeedbackChanged += Feedback;
        next.Navigation.PropertyChanged += StateChanged;
        next.PropertyChanged += StateChanged;
        next.Overlays.Changed += UpdateOverlays;
        UpdateOverlays(null, EventArgs.Empty);
        UpdatePage();
    }

    private readonly DispatcherTimer _cue = new() { Interval = TimeSpan.FromMilliseconds(16) };
    private void Feedback()
    {
        if (_vm == null) { _cue.Stop(); return; }
        var ms = System.Diagnostics.Stopwatch.GetElapsedTime(_vm.SavedAt).TotalMilliseconds;
        bool reduced = Shared.Motion.Reduced || _vm.Reader.Split;
        var frame = _vm.AdvanceFeedback(ms, reduced);
        Reader.ShowFeedback(frame);
        Dot.Opacity = frame.Dot;
        Dot.RenderTransform = new ScaleTransform(.55+.45*frame.Dot, .55+.45*frame.Dot);
        if (frame.Highlight > 0 && _vm.Navigation.Unseen != null)
            Tab0.Background = new SolidColorBrush(ActualThemeVariant == ThemeVariant.Dark
                ? Color.Parse("#F5A1CC") : Color.Parse("#983E73"), .18 * frame.Highlight);
        else Tab0.ClearValue(BackgroundProperty);
        if (reduced || ms >= 3300) _cue.Stop();
        else _cue.Start();
    }
    private void StateChanged(object? sender, System.ComponentModel.PropertyChangedEventArgs args) => UpdatePage();
    private void ThemeIcon() => Appearance.Glyph = ActualThemeVariant == ThemeVariant.Dark ? "sun" : "moon";
    private void UpdatePage()
    {
        if (_vm == null) return;
        ThemeIcon();
        var page = _vm.Navigation.Page;
        if (_vm.IsLive && Header.IsVisible) Analysis.Offset = default;
        Pitch.IsVisible = page == Destination.Pitch;
        if (Pitch.IsVisible && !_vm.Navigation.Locked && !_suspended &&
            (_vm.Overlays.Top == null || _vm.Overlays.Top is Features.PitchMatch.PitchRangeViewModel))
            _vm.Pitch.Activate();
        else _vm.Pitch.Deactivate();
        Reader.IsVisible = page == Destination.Read;
        Modes.IsVisible = page != Destination.Analysis;
        Header.IsVisible = NavigationBar.IsVisible = !_vm.IsLive;
        Dot.IsVisible = _vm.Navigation.Unseen != null;
        for (int i = 0; i < _tabs.Length; i++)
        {
            bool selected = (int)page == i;
            _tabs[i].Classes.Set("selectedTab", selected);
            Avalonia.Automation.AutomationProperties.SetHelpText(_tabs[i], selected ? "Current page" :
                i == 0 && _vm.Navigation.Unseen is int id ? $"New take #{id}" : "");
        }
        SizeLayout();
    }

    private bool _split;
    private void SizeLayout()
    {
        var width = SafeContent.Bounds.Width;
        var wide = width >= 920;
        var split = wide && width > SafeContent.Bounds.Height && _vm?.Navigation.Page == Destination.Read;
        Analysis.IsVisible = split || _vm?.Navigation.Page == Destination.Analysis;
        if (_split != split)
        {
            _split = split;
            Workspace.ColumnDefinitions = new ColumnDefinitions(split ? "44*,1,56*" : "0,0,*");
            Grid.SetColumnSpan(Modes, split ? 1 : 3);
            Divider.IsVisible = SplitHeading.IsVisible = split;
            RecordPanel.IsVisible = !split;
            _vm?.SetSplit(split);
            if (split)
            {
                Analysis.Offset = default;
                if (_cue.IsEnabled) Feedback();
            }
        }
        Brand.FontSize = wide || !Analysis.IsVisible ? 19 : width < 355 ? 24 : 30;
        Tagline.IsVisible = !wide && Analysis.IsVisible && width > 355;
        var inset = wide ? 24 : width <= 355 ? 10 : 17;
        Dashboard.Margin = new Thickness(inset, 12, inset, 36);
        Modes.Margin = new Thickness(inset, 4, inset, 14);
        Header.Margin = wide ? new Thickness(24, 10) : new Thickness(inset, 9, 8, 4);
        if (_wide == wide) return;
        _wide = wide;
        Header.MinHeight = wide ? 48 : 44;
        Grid.SetRow(NavigationBar, wide ? 0 : 2);
        NavigationBar.Width = wide ? 454 : double.NaN;
        NavigationBar.HorizontalAlignment = wide ? HorizontalAlignment.Center : HorizontalAlignment.Stretch;
        NavigationBar.Padding = wide ? new Thickness(0) : new Thickness(8, 5, 8, 8);
        if (wide) NavigationBar.Background = Brushes.Transparent;
        else NavigationBar.ClearValue(Border.BackgroundProperty);
        Tabs.ColumnSpacing = wide ? 5 : 0;
        for (var i = 0; i < _tabs.Length; i++)
        {
            _tabs[i].Height = wide ? 44 : 54;
            _stacks[i].Spacing = wide ? 8 : 4;
            _stacks[i].Orientation = wide ? Orientation.Horizontal : Orientation.Vertical;
            ((TextBlock)_stacks[i].Children[1]).FontSize = wide ? 15 : 12;
        }
    }

    private void ChangePage(object? sender, RoutedEventArgs args)
    {
        if (sender is Button { Tag: string value } && int.TryParse(value, out var i))
            _vm?.Navigation.Visit((Destination)i);
    }
    private void OpenSettings(object? sender, RoutedEventArgs args)
    {
        if (_vm is { Navigation.Locked: false } vm)
        {
            vm.Overlays.Push(new SettingsPage());
            vm.Record.Microphone.RequestRefresh();
        }
    }

    // Keep parent pages mounted under dialogs so scroll, selection and draft text survive Back.
    private void UpdateOverlays(object? sender, EventArgs args)
    {
        if (_vm == null) return;
        var host = _vm.Overlays;
        IInputElement? restore = null;
        foreach (var (key, layer) in _layers.ToArray())
        {
            if (host.Overlays.Contains(key)) continue;
            restore = layer.Focus;
            if (key is ISecondaryPage secondary) secondary.Leaving();
            Layers.Children.Remove(layer.View);
            _layers.Remove(key);
        }
        foreach (var key in host.Overlays)
        {
            if (!_layers.TryGetValue(key, out var layer))
            {
                var focus = TopLevel.GetTopLevel(this)?.FocusManager?.GetFocusedElement();
                Control view = key switch
                {
                    SettingsPage => new SettingsView { DataContext = _vm },
                    _ => new ContentControl { Content = key, HorizontalContentAlignment = HorizontalAlignment.Stretch,
                        VerticalContentAlignment = VerticalAlignment.Stretch }
                };
                layer = (view, focus);
                _layers.Add(key, layer);
                Layers.Children.Add(view);
                KeyboardNavigation.SetTabNavigation(view, KeyboardNavigationMode.Cycle);
            }
            layer.View.IsEnabled = ReferenceEquals(key, host.Top);
        }
        Main.IsEnabled = !host.IsOpen;
        if (restore != null) Dispatcher.UIThread.Post(() => restore.Focus(), DispatcherPriority.Loaded);
        UpdatePage();
    }

    // Android's back button / gesture closes what is open over the page, like Esc.
    // (The view can move to a new TopLevel when the Activity is re-created.)
    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e);
        _topLevel = TopLevel.GetTopLevel(this);
        if (_topLevel is Window w) { w.Deactivated += WindowLeft; w.Activated += WindowEntered; }
        Shared.Motion.Paused += Suspend;
        Shared.Motion.Resumed += Resume;
        Resume(null, EventArgs.Empty);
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
        if (_topLevel is Window w) { w.Deactivated -= WindowLeft; w.Activated -= WindowEntered; }
        Shared.Motion.Paused -= Suspend;
        Shared.Motion.Resumed -= Resume;
        Suspend(null, EventArgs.Empty);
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
        if (DataContext is not ShellViewModel vm || (!vm.Overlays.IsOpen && (vm.Navigation.Page == Destination.Analysis || vm.Navigation.Locked))) return;
        vm.CloseOverlayCommand.Execute(null);
        e.Handled = true;
    }
}
