using CommunityToolkit.Mvvm.Input;
using Reyfen.Timbratune.Shared.Platform;

namespace Reyfen.Timbratune.Features.Import;

/// <summary>
/// "Open .tmbr files with Timbratune?" over the page, after a press of Import. Closing it any
/// other way (Esc) is "Not now".
/// </summary>
public sealed partial class AssociationOfferViewModel(AssociationChoice choice, bool last,
    Action<AssociationOfferViewModel> close) : IDisposable
{
    private readonly TaskCompletionSource _closed = new(TaskCreationOptions.RunContinuationsAsynchronously);

    /// <summary>Completes when the question is gone (whatever was answered).</summary>
    public Task Closed => _closed.Task;

    public bool CanPostpone => !last;

    [RelayCommand]
    private void Yes()
    {
        choice.YesCommand.Execute(null);
        close(this);
    }

    [RelayCommand]
    private void NotNow() => close(this);

    [RelayCommand]
    private void Never()
    {
        choice.NeverCommand.Execute(null);
        close(this);
    }

    public void Dispose() => _closed.TrySetResult();
}
