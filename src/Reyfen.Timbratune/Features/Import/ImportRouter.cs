using Reyfen.Timbratune.Core.Storage.Settings;
using Reyfen.Timbratune.Shared.Navigation;
using Reyfen.Timbratune.Shared.Platform;

namespace Reyfen.Timbratune.Features.Import;

/// <summary>Opens Import's questions over the page (one at a time).</summary>
public sealed class ImportRouter(IOverlayHost overlays, ImportManager manager, AssociationChoice association) : RouterBase(overlays)
{
    /// <summary>Counts a press of Import and asks about .tmbr files when due; completes when closed.</summary>
    public Task OfferAssociationAsync()
    {
        var question = association.CountImport();
        if (question == AssociationQuestion.None) return Task.CompletedTask;
        CloseAll<AssociationOfferViewModel>();
        var offer = new AssociationOfferViewModel(association, question == AssociationQuestion.Last, o => Close(o));
        Open(offer);
        return offer.Closed;
    }

    /// <summary>Shows the offer; completes when it is closed, whatever was chosen.</summary>
    public Task OfferFfmpegAsync()
    {
        CloseAll<FfmpegOfferViewModel>();
        var offer = new FfmpegOfferViewModel(manager, o => Close(o));
        Open(offer);
        return offer.Closed;
    }
}

/// <summary>The Import feature's settings.</summary>
public static class ImportSettings
{
    /// <summary>"Not now" was chosen on the FFmpeg offer: it isn't shown unasked again. Device-only (it is about this machine).</summary>
    public static readonly SettingKey<bool> FfmpegOfferDeclined =
        new("import.ffmpegOfferDeclined", false, SettingScope.Device, SettingsJson.Default.Boolean);
}
