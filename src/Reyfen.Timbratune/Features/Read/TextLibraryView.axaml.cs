using Reyfen.Timbratune.Services;
using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Reyfen.Timbratune.Controls;

namespace Reyfen.Timbratune.Features.Read;

public partial class TextLibraryView : UserControl
{
    private TextLibraryViewModel? _vm;
    public TextLibraryView()
    {
        InitializeComponent();
        Loaded += (_, _) =>
        {
            _vm = DataContext as TextLibraryViewModel;
            if (_vm != null) _vm.Refresh += Refresh;
            Refresh();
        };
        Unloaded += (_, _) => { if (_vm != null) _vm.Refresh -= Refresh; };
    }

    private void Refresh()
    {
        if (_vm is not { } vm) return;
        var id = List.Children.OfType<Button>().FirstOrDefault(b => b.IsFocused)?.Tag;
        List.Children.Clear();
        if (vm.Reader.Recorded is { } saved) Group("From this take", [saved]);
        Group("Presets", vm.Reader.Presets);
        Group("My texts", vm.Reader.Personal, personal: true);
        if (id != null) List.Children.FirstOrDefault(c => Equals(c.Tag, id))?.Focus();

        void Group(string name, IEnumerable<Passage> items, bool personal = false)
        {
            List.Children.Add(new TextBlock { Text = name, Classes = { "practiceHint" }, Margin = new Thickness(10,18,0,0) });
            foreach (var t in items)
            {
                bool current = vm.Reader.Current?.Id == t.Id && !vm.Selecting;
                bool selected = vm.Contains(t.Id);
                var content = new DockPanel();
                var mark = new Border
                {
                    Width = 20, Height = 20, CornerRadius = new CornerRadius(6), Margin = new Thickness(8,0,0,0),
                    BorderThickness = new Thickness(vm.Selecting ? 1.5 : 0), IsVisible = current || (personal && vm.Selecting),
                    Child = new PracticeIcon { Width = 16, Height = 16, Glyph = "check", IsVisible = selected || current }
                };
                mark.Bind(Border.BorderBrushProperty, mark.GetResourceObservable("PMultiEdge"));
                if (selected)
                {
                    mark.Bind(Border.BackgroundProperty, mark.GetResourceObservable("PMultiEdge"));
                    mark.Child!.Bind(PracticeIcon.ForegroundProperty, mark.GetResourceObservable("PSurface"));
                }
                DockPanel.SetDock(mark, Dock.Right);
                content.Children.Add(mark);
                content.Children.Add(new TextBlock { Text = t.Title, VerticalAlignment = VerticalAlignment.Center, TextWrapping = TextWrapping.Wrap });
                Button row = personal ? new HoldButton() : new Button();
                row.Content = content;
                row.Tag = t.Id;
                row.Classes.Add("practice");
                row.Classes.Add("passage");
                row.IsEnabled = personal || !vm.Selecting;
                row.Classes.Set("current", current);
                row.Classes.Set("picked", selected);
                AutomationProperties.SetName(row, t.Title + (selected ? ", selected" : current ? ", current" : ""));
                if (row is HoldButton selectable) selectable.Held += () => vm.Toggle(t);
                row.Click += async (_, _) => await vm.PickAsync(t);
                List.Children.Add(row);
            }
        }
    }
}
