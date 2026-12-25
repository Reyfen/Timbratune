using Avalonia.Controls;

namespace Reyfen.Timbratune.Features.Record;

public partial class RecordPanelView : UserControl
{
    private bool? _idleInline, _runningInline;

    // Leave at least 210 for the name and 110 for Import. The panel caps the
    // name field at 412 even in a maximized desktop window.
    public static bool FitsSingleRow(double contentWidth) => contentWidth >= 560;

    private void LayoutIdle(object? sender, SizeChangedEventArgs e)
    {
        if (!e.WidthChanged) return;
        bool inline = FitsSingleRow(e.NewSize.Width);
        if (_idleInline == inline) return;
        _idleInline = inline;
        Idle.ColumnDefinitions = new(inline ? "*,340" : "*");
        Idle.RowDefinitions = new(inline ? "Auto" : "Auto,Auto");
        Grid.SetRow(Actions, inline ? 0 : 1);
        Grid.SetColumn(Actions, inline ? 1 : 0);
    }

    public RecordPanelView() => InitializeComponent();

    private void LayoutRunning(object? sender, SizeChangedEventArgs e)
    {
        if (!e.WidthChanged) return;
        bool inline = e.NewSize.Width >= 600;
        RecordingLabel.IsVisible = e.NewSize.Width >= 312;
        if (inline == _runningInline) return;
        _runningInline = inline;
        Running.ColumnDefinitions = new(inline ? "*,284,Auto" : "*,Auto");
        Running.RowDefinitions = new(inline ? "Auto" : "Auto,Auto");
        Grid.SetColumn(LiveRange, inline ? 1 : 0);
        Grid.SetRow(LiveRange, inline ? 0 : 1);
        Grid.SetColumnSpan(LiveRange, inline ? 1 : 2);
        Grid.SetColumn(Finish, inline ? 2 : 1);
    }
}
