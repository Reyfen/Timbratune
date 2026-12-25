using Avalonia;
using Avalonia.Controls;
using Avalonia.Threading;
using Avalonia.VisualTree;

namespace Reyfen.Timbratune.Features.TakeLibrary;

public sealed record CardStyle(string Label, string Icon)
{
    public static CardStyle[] Choices { get; } = [new("Full","full"), new("Medium","medium"), new("Minimized","mini")];
    public override string ToString() => Label;
}

public record SavedRow(TakeCardViewModel[] Cards, int Count);

public sealed class SavedRowView : Grid
{
    public SavedRowView()
    {
        DataContextChanged += (_, _) =>
        {
            Children.Clear();
            if (DataContext is not SavedRow row) return;
            ColumnSpacing = 14;
            ColumnDefinitions = new ColumnDefinitions(string.Join(",", Enumerable.Repeat("*", row.Count)));
            Margin = new Thickness(0, 0, 0, row.Count > 1 ? 14 : 9);
            foreach (var vm in row.Cards)
            {
                var card = new SavedCard { DataContext = vm, VerticalAlignment = Avalonia.Layout.VerticalAlignment.Top };
                SetColumn(card, Children.Count);
                Children.Add(card);
            }
        };
    }
}

public partial class TakeCardsView : UserControl
{
    private TakeLibraryViewModel? _vm;
    private int _columns;
    public TakeCardsView()
    {
        InitializeComponent();
        Loaded += (_, _) =>
        {
            _vm = DataContext as TakeLibraryViewModel;
            if (_vm != null) _vm.RowsChanged += Populate;
            Populate();
        };
        Unloaded += (_, _) => { if (_vm != null) _vm.RowsChanged -= Populate; };
        SizeChanged += (_, _) =>
        {
            Density.Classes.Set("compact", Bounds.Width <= 375);
            Density.Width = Bounds.Width <= 375 ? 78 : 149;
            var inset = Bounds.Width <= 355 ? 10 : Bounds.Width >= 800 ? 26 : 17;
            Page.Margin = new Thickness(inset, 10, inset, 14);
            Page.MaxWidth = Math.Min(1300, Bounds.Width > 800 ? Bounds.Width * .88 : double.PositiveInfinity);
        };
        Viewport.SizeChanged += (_, _) => { if (Columns() != _columns) Populate(); };
    }
    public static int ColumnsFor(double width, bool minimized) =>
        Math.Clamp((int)((width + 14) / ((minimized ? 300 : 380) + 14)), 1, 3);

    private int Columns() => ColumnsFor(Viewport.Bounds.Width - Rows.Margin.Left - Rows.Margin.Right, _vm?.Density == 2);
    private void Populate()
    {
        if (_vm == null) return;
        var first = Rows.GetVisualDescendants().OfType<SavedCard>()
            .FirstOrDefault(c => c.TranslatePoint(new Point(0, c.Bounds.Height), Viewport)?.Y > 0);
        var id = (first?.DataContext as TakeCardViewModel)?.Id;
        _columns = Columns();
        var rows = _vm.Items.Chunk(_columns).Select(chunk => new SavedRow(chunk, _columns)).ToArray();
        Rows.ItemsSource = rows;
        if (id == null) return;
        var row = Array.FindIndex(rows, r => r.Cards.Any(c => c.Id == id));
        if (row < 0) return;
        Dispatcher.UIThread.Post(() =>
        {
            if (Rows.ItemsSource != rows || !IsLoaded) return;
            Rows.ScrollIntoView(row);
            if (Rows.ContainerFromIndex(row) is Control container &&
                container.TranslatePoint(default, Viewport) is Point point)
                Viewport.Offset = new Vector(0, Math.Max(0, Viewport.Offset.Y + point.Y));
        }, DispatcherPriority.Loaded);
    }
}
