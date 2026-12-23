using Avalonia.Controls;

namespace Reyfen.Timbratune.Features.Record;

public partial class RecordPanelView : UserControl
{
    private (bool SingleRow, bool StackActions)? _idle;
    private (bool Inline, bool HasSource, bool Narrow)? _settings;
    private bool? _runningInline;

    public RecordPanelView()
    {
        InitializeComponent();
        SourcePicker.PropertyChanged += (_, e) =>
        {
            if (e.Property == IsVisibleProperty) ArrangeIdle();
        };
    }

    private void LayoutReady(object? sender, SizeChangedEventArgs e)
    {
        if (e.WidthChanged) ArrangeIdle();
    }

    // Keep the same input and pickers alive when rotating or resizing, including focus and text.
    private void ArrangeIdle()
    {
        double width = Ready.Bounds.Width;
        bool inline = width >= 694 && !SourcePicker.IsVisible;
        bool stacked = width < 446;
        if (_idle == (inline, stacked)) { ArrangeSettings(); return; }
        _idle = (inline, stacked);
        Ready.ColumnDefinitions = new(inline ? "*,240" : "*");
        Ready.RowDefinitions = new(inline ? "Auto" : "Auto,Auto");
        Grid.SetRow(Settings, inline ? 0 : 1);
        Grid.SetColumn(Settings, inline ? 1 : 0);

        Entry.ColumnDefinitions = new(stacked ? "*" : "*,252");
        Entry.RowDefinitions = new(stacked ? "Auto,Auto" : "Auto");
        Grid.SetRow(Actions, stacked ? 1 : 0);
        Grid.SetColumn(Actions, stacked ? 0 : 1);
        ArrangeSettings();
    }

    private void LayoutSettings(object? sender, SizeChangedEventArgs e)
    {
        if (e.WidthChanged) ArrangeSettings();
    }

    private void ArrangeSettings()
    {
        bool inline = SourcePicker.IsVisible && Settings.Bounds.Width >= 546;
        var mode = (inline, SourcePicker.IsVisible, Settings.Bounds.Width <= 400);
        if (_settings == mode) return;
        _settings = mode;
        Settings.ColumnDefinitions = new(inline ? "240,*" : "*");
        Settings.RowDefinitions = new(!inline && SourcePicker.IsVisible ? "Auto,Auto" : "Auto");
        Grid.SetRow(SourcePicker, inline ? 0 : 1);
        Grid.SetColumn(SourcePicker, inline ? 1 : 0);
        IdleRange.MaxWidth = Settings.Bounds.Width > 400 ? 240 : double.PositiveInfinity;
        IdleRange.HorizontalAlignment = Settings.Bounds.Width > 400
            ? Avalonia.Layout.HorizontalAlignment.Left : Avalonia.Layout.HorizontalAlignment.Stretch;
    }

    private void LayoutRunning(object? sender, SizeChangedEventArgs e)
    {
        if (!e.WidthChanged) return;
        bool inline = e.NewSize.Width >= 560;
        RecordingLabel.IsVisible = e.NewSize.Width >= 312;
        if (inline == _runningInline) return;
        _runningInline = inline;
        Running.ColumnDefinitions = new(inline ? "*,240,Auto" : "*,Auto");
        Running.RowDefinitions = new(inline ? "Auto" : "Auto,Auto");
        Grid.SetColumn(LiveRange, inline ? 1 : 0);
        Grid.SetRow(LiveRange, inline ? 0 : 1);
        Grid.SetColumnSpan(LiveRange, inline ? 1 : 2);
        Grid.SetColumn(Finish, inline ? 2 : 1);
    }
}
