using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.Platform;
using Avalonia.Threading;

namespace Reyfen.Timbratune.Features.Read;

public partial class EditorView : UserControl
{
    private TopLevel? _root;
    private EditorViewModel? _editor;
    private Rect? _keyboard;
    public EditorView()
    {
        InitializeComponent();
        SizeChanged += (_, _) => Resize();
        Loaded += (_, _) =>
        {
            _editor = DataContext as EditorViewModel;
            if (_editor != null) _editor.FocusMissing += FocusField;
            _root = TopLevel.GetTopLevel(this);
            if (_root?.InputPane is { } pane) pane.StateChanged += Keyboard;
            Title.Focus();
        };
        Unloaded += (_, _) =>
        {
            if (_editor != null) _editor.FocusMissing -= FocusField;
            if (_root?.InputPane is { } pane) pane.StateChanged -= Keyboard;
            _editor = null;
            _root = null;
        };
    }

    private void FocusField(bool title) => (title ? Title : Body).Focus();

    private void Keyboard(object? sender, InputPaneStateEventArgs e)
    {
        _keyboard = e.NewState == InputPaneState.Open && e.EndRect.Height > 0 ? e.EndRect : null;
        Resize();
        Dispatcher.UIThread.Post(() => (Title.IsFocused ? Title : Body).BringIntoView(), DispatcherPriority.Loaded);
    }

    private void Resize()
    {
        // Only subtract the overlap. Some platforms already resize the window.
        var overlap = _keyboard is { } keyboard && _root != null &&
            this.TranslatePoint(new Point(0, Bounds.Height), _root) is Point bottom
            ? Math.Clamp(bottom.Y - keyboard.Y, 0, Math.Max(0, Bounds.Height - 160)) : 0;
        Page.Margin = new Thickness(17, 10, 17, 14 + overlap);
        Fields.MinHeight = Math.Max(150, Bounds.Height - overlap - 175);
    }
}
