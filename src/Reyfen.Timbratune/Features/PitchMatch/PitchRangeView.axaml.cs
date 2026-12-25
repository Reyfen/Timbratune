using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Input;
using Reyfen.Timbratune.Controls;

namespace Reyfen.Timbratune.Features.PitchMatch;

public partial class PitchRangeView : UserControl
{
    public PitchRangeView()
    {
        InitializeComponent();
        Loaded += (_, _) =>
        {
            if (DataContext is not PitchRangeViewModel vm) return;
            Options.Children.Clear();
            foreach (var range in PitchMatchViewModel.Layouts)
            {
                bool active = vm.Pitch.Layout == range;
                var row = new Grid { ColumnDefinitions = new ColumnDefinitions("*,Auto,28") };
                row.Children.Add(new TextBlock { Text = range.Name, VerticalAlignment = VerticalAlignment.Center });
                var ends = new TextBlock { Text = range.Ends, VerticalAlignment = VerticalAlignment.Center };
                Grid.SetColumn(ends, 1);
                row.Children.Add(ends);
                var check = new PracticeIcon { Glyph = "check", Width = 18, Height = 18, IsVisible = active, HorizontalAlignment = HorizontalAlignment.Right };
                Grid.SetColumn(check, 2);
                row.Children.Add(check);
                var button = new Button { Classes = { "practice" }, Height = 52, Content = row,
                    HorizontalContentAlignment = HorizontalAlignment.Stretch, HorizontalAlignment = HorizontalAlignment.Stretch };
                button.Classes.Set("chosen", active);
                button.Click += (_, _) => vm.Pitch.Choose(range);
                Options.Children.Add(button);
                if (active) button.Focus();
            }
        };
    }

    private void Dismiss(object? sender, PointerPressedEventArgs args) =>
        (DataContext as PitchRangeViewModel)?.CloseCommand.Execute(null);
}
