using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;

namespace Reyfen.Timbratune.Shared.Navigation;

public enum Destination { Analysis, Pitch, Read }

public interface ISecondaryPage
{
    bool Back() => false;
    void Leaving() { }
}

public sealed partial class PracticeNavigation(IOverlayHost overlays) : ObservableObject
{
    [ObservableProperty] private Destination _page;
    [ObservableProperty] private bool _locked;
    [ObservableProperty] private int? _unseen;
    public Action<int?>? OpenLibrary { get; set; }
    public void Visit(Destination page)
    {
        if (Locked) return;
        Page = page;
        while (overlays.Top is { } top) overlays.Close(top);
        if (page == Destination.Analysis) Unseen = null;
    }

    [RelayCommand]
    public void Back()
    {
        if (overlays.Top is ISecondaryPage secondary && secondary.Back()) return;
        if (!overlays.CloseTop() && !Locked) Visit(Destination.Analysis);
    }
}
