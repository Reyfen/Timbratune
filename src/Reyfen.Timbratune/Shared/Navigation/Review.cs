using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;

namespace Reyfen.Timbratune.Shared.Navigation;

/// <summary>One review per immutable list of IDs. A canceled review never clears its owner's selection.</summary>
public sealed partial class Review(IOverlayHost host, string title, string summary, bool sharing,
    Func<bool, Task> confirm) : ObservableObject, ISecondaryPage
{
    public string Title => title;
    public string Summary => summary;
    public bool Sharing => sharing;
    public string ActionName => sharing ? "Share" : "Delete";
    [ObservableProperty] private bool _busy;
    [ObservableProperty] private string? _error;
    [ObservableProperty] private int _format;
    public bool Back() => Busy;

    [RelayCommand]
    private void Cancel() { if (!Busy) host.Close(this); }

    [RelayCommand]
    private async Task ConfirmAsync()
    {
        if (Busy) return;
        Busy = true;
        try { await confirm(Format == 1); host.Close(this); }
        catch (Exception ex) { Error = ex.Message; }
        finally { Busy = false; }
    }
}
