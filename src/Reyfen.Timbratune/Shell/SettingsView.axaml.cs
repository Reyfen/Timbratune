using Avalonia.Controls;
using Avalonia.Interactivity;
using Reyfen.Timbratune.Shared.Navigation;

namespace Reyfen.Timbratune.Shell;

public sealed class SettingsPage : ISecondaryPage;

public partial class SettingsView : UserControl
{
    public SettingsView() => InitializeComponent();
    private void OpenTakes(object? sender, RoutedEventArgs args) =>
        (DataContext as ShellViewModel)?.Navigation.OpenLibrary?.Invoke(null);
}
