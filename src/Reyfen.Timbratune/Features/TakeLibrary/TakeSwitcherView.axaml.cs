using System.ComponentModel;
using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Interactivity;
using Avalonia.Media;

namespace Reyfen.Timbratune.Features.TakeLibrary;

public partial class TakeSwitcherView : UserControl
{
    private TakeLibraryViewModel? _library;
    private readonly List<Button> _takes = [];
    private bool _expanded;

    public TakeSwitcherView()
    {
        InitializeComponent();
        DataContextChanged += (_, _) => Connect();
        Strip.SizeChanged += (_, e) => { if (e.WidthChanged) Fit(); };
    }

    protected override void OnAttachedToVisualTree(VisualTreeAttachmentEventArgs e)
    {
        base.OnAttachedToVisualTree(e);
        Connect();
    }

    protected override void OnDetachedFromVisualTree(VisualTreeAttachmentEventArgs e)
    {
        if (_library is not null) _library.PropertyChanged -= OnLibraryChanged;
        _library = null;
        base.OnDetachedFromVisualTree(e);
    }

    private void Connect()
    {
        if (_library is not null) _library.PropertyChanged -= OnLibraryChanged;
        _library = DataContext as TakeLibraryViewModel;
        if (_library is not null) _library.PropertyChanged += OnLibraryChanged;
        Rebuild();
    }

    private void OnLibraryChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName == nameof(TakeLibraryViewModel.ShowSwitcher)) Rebuild();
        if (e.PropertyName == nameof(TakeLibraryViewModel.ActiveId)) Fit();
    }

    private void Rebuild()
    {
        Strip.Children.RemoveRange(1, _takes.Count);
        _takes.Clear();
        _expanded = false;
        if (_library is { ShowSwitcher: true })
        {
            foreach (var item in _library.Items)
            {
                var text = new TextBlock { Text = item.PickerText, TextWrapping = TextWrapping.NoWrap,
                    TextTrimming = TextTrimming.CharacterEllipsis };
                var button = new Button { Classes = { "pick" }, Command = item.SelectCommand, Content = text };
                text.Bind(TextBlock.ForegroundProperty, button.GetObservable(ForegroundProperty));
                ToolTip.SetTip(button, item.PickerText);
                AutomationProperties.SetName(button, item.PickerText);
                _takes.Add(button);
                Strip.Children.Insert(_takes.Count, button);
            }
        }
        Fit();
    }

    private void Toggle(object? sender, RoutedEventArgs e)
    {
        _expanded = !_expanded;
        Fit();
        if (!_expanded) Avalonia.Threading.Dispatcher.UIThread.Post(() => More.BringIntoView(),
            Avalonia.Threading.DispatcherPriority.Loaded);
    }

    // Measure real chips, including bold selection and emoji. Only the displayed chips are
    // reachable by touch, keyboard and accessibility. An older selection survives collapse.
    private void Fit()
    {
        double width = Strip.Bounds.Width;
        if (_library is null || width <= 0 || _takes.Count == 0 || _takes.Count != _library.Items.Count) return;
        var available = new Size(width, double.PositiveInfinity);
        Viewing.Measure(available);
        var widths = new double[_takes.Count];
        int active = -1;
        for (int i = 0; i < _takes.Count; i++)
        {
            var button = _takes[i];
            button.IsVisible = true;
            bool selected = _library.Items[i].Id == _library.ActiveId;
            if (selected) active = i;
            button.Classes.Set("active", selected);
            button.MaxWidth = Math.Clamp(width - More.Width - Strip.ItemSpacing - 1, 48, 260);
            button.Measure(available);
            widths[i] = Math.Ceiling(button.DesiredSize.Width);
        }
        var visible = VisibleCount(Math.Floor(width), Math.Ceiling(Viewing.DesiredSize.Width), widths, More.Width, Strip.ItemSpacing, active);
        More.IsVisible = visible < widths.Length;
        if (!More.IsVisible) _expanded = false;
        if (!_expanded && More.IsVisible)
        {
            int prefix = active >= visible ? visible - 1 : visible;
            for (int i = prefix; i < _takes.Count; i++) _takes[i].IsVisible = i == active;
        }
        string action = _expanded ? "Show fewer takes" : "Show all takes";
        More.Content = _expanded ? "Less" : "…";
        More.FontSize = _expanded ? 12 : 17;
        ToolTip.SetTip(More, action);
        AutomationProperties.SetName(More, action);
    }

    public static int VisibleCount(double width, double label, IReadOnlyList<double> chips,
        double toggle, double spacing, int active)
    {
        // Try the whole list first. If it overflows, reserve room for the toggle and active
        // take at the end of each candidate prefix, without remeasuring earlier rows.
        int row = 1, best = 0;
        double used = label;
        for (int i = 0; i < chips.Count; i++)
        {
            int candidateRow = row;
            double candidateUsed = used;
            if (active >= i) Add(chips[active], ref candidateRow, ref candidateUsed);
            Add(toggle, ref candidateRow, ref candidateUsed);
            if (candidateRow <= 2) best = i + (active >= i ? 1 : 0);
            Add(chips[i], ref row, ref used);
            if (row > 2) return Math.Max(1, best);
        }
        return chips.Count;

        void Add(double size, ref int line, ref double occupied)
        {
            if (occupied + spacing + size <= width) occupied += spacing + size;
            else { line++; occupied = size; }
        }
    }
}
