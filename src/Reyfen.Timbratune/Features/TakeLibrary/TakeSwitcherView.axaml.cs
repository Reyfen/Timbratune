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
    private readonly List<TakeCardViewModel> _candidates = [];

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
        if (_library is not null) { _library.PropertyChanged -= OnLibraryChanged; _library.Highlight -= Emphasize; }
        _library = null;
        base.OnDetachedFromVisualTree(e);
    }

    private void Connect()
    {
        if (_library is not null) { _library.PropertyChanged -= OnLibraryChanged; _library.Highlight -= Emphasize; }
        _library = DataContext as TakeLibraryViewModel;
        if (_library is not null) { _library.PropertyChanged += OnLibraryChanged; _library.Highlight += Emphasize; }
        Rebuild();
    }

    private async void Emphasize(int id)
    {
        int i = _candidates.FindIndex(c => c.Id == id);
        if (i < 0) return;
        var chip = _takes[i];
        chip.BorderThickness = new Thickness(2);
        chip.Bind(BorderBrushProperty, chip.GetResourceObservable("PLilac"));
        await Task.Delay(1300);
        chip.ClearValue(BorderThicknessProperty);
        chip.ClearValue(BorderBrushProperty);
    }

    private void OnLibraryChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName == nameof(TakeLibraryViewModel.ActiveId)) Rebuild();
    }

    private void OpenSaved(object? sender, RoutedEventArgs e) => _library?.Open();

    private void Rebuild()
    {
        foreach (var b in _takes) Strip.Children.Remove(b);
        _takes.Clear();
        _candidates.Clear();
        if (_library == null) return;
        // Keep the active take last until the measured prefix reaches it.
        if (_library.Items.FirstOrDefault(c => c.IsActive) is { } active) Insert(0, active);
        Fit();
    }

    private void Insert(int index, TakeCardViewModel card)
    {
        var label = new TextBlock { Text = $"#{card.Id} · {card.Label}", TextTrimming = TextTrimming.CharacterEllipsis };
        var content = new DockPanel();
        if (card.IsLatest)
        {
            var star = new TextBlock { Text = " ★" };
            DockPanel.SetDock(star, Dock.Right);
            content.Children.Add(star);
        }
        content.Children.Add(label);
        var button = new Controls.HoldButton
        {
            Content = content, Height = 22, FontSize = 12, Padding = new Thickness(9, 0), CornerRadius = new CornerRadius(14),
            FontWeight = card.IsActive ? FontWeight.Bold : FontWeight.Normal, Command = card.SelectCommand,
            Classes = { "practice" }
        };
        button.Classes.Set("record", card.IsActive);
        if (!card.IsActive)
        {
            button.BorderThickness = new Thickness(1);
            button.Bind(BorderBrushProperty, button.GetResourceObservable("PRule"));
        }
        button.Held += () => _library?.Open(card.Id);
        AutomationProperties.SetName(button, card.PickerText);
        ToolTip.SetTip(button, card.PickerText);
        Strip.Children.Insert(index + 1, button);
        _candidates.Insert(index, card);
        _takes.Insert(index, button);
    }

    private void Fit()
    {
        var w = Math.Floor(Strip.Bounds.Width);
        if (w <= 0 || _library == null || _library.Items.Count == 0) return;
        Size available = new(w, double.PositiveInfinity);
        Viewing.Measure(available);
        Saved.Measure(available);
        var max = Math.Clamp(w - Math.Max(Viewing.DesiredSize.Width, Saved.DesiredSize.Width) - 8, 50, 260);
        double MeasureChip(Button button)
        {
            button.IsVisible = true;
            button.MaxWidth = max;
            button.Measure(available);
            return Math.Ceiling(button.DesiredSize.Width);
        }

        // Two full widths are an upper bound. Realize just that many recent chips,
        // reusing them on resize even for libraries with thousands of recordings.
        var widths = new List<double>(_takes.Count);
        double remaining = 2 * w - Viewing.DesiredSize.Width - Saved.DesiredSize.Width;
        for (int i = 0; i < _library.Items.Count && remaining > 0; i++)
        {
            var card = _library.Items[i];
            if (i == _takes.Count || _candidates[i] != card) Insert(i, card);
            var width = MeasureChip(_takes[i]);
            widths.Add(width);
            remaining -= width + Strip.ItemSpacing;
        }
        int active = Math.Max(0, _candidates.FindIndex(c => c.IsActive));
        // A selected older recording may be beyond the prefix after a resize.
        int selected = Math.Min(active, widths.Count);
        if (active >= widths.Count) widths.Add(MeasureChip(_takes[active]));
        int count = VisibleCount(w - 1, Viewing.DesiredSize.Width, widths, Saved.DesiredSize.Width, Strip.ItemSpacing, selected);
        for (int i = 0; i < _takes.Count; i++)
            _takes[i].IsVisible = i == active || i < count - (selected >= count ? 1 : 0);
    }

    public static int VisibleCount(double width, double label, IReadOnlyList<double> chips,
        double toggle, double spacing, int active)
    {
        for (var n = chips.Count; n > 0; n--)
        {
            double used = label;
            int lines = 1;
            for (int i = 0; i <= n; i++)
            {
                var size = i == n ? toggle : chips[i == n - 1 && active >= n ? active : i];
                if (used + spacing + size <= width) used += spacing + size;
                else { used = size; lines++; }
            }
            if (lines <= 2) return n;
        }
        return Math.Min(1, chips.Count);
    }
}
