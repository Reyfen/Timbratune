using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Reyfen.Timbratune.Core.Storage.Settings;

namespace Reyfen.Timbratune.Shell;

public interface ITakeAssociation
{
    void Enable();
    void RefreshPath();
    void Remove();
}

public sealed partial class AssociationChoice : ObservableObject
{
    public static readonly SettingKey<string> Answer =
        new("shell.tmbr", "ask", SettingScope.Device, SettingsJson.Default.String);

    private readonly ISettings _settings;
    private readonly ITakeAssociation? _association;

    public AssociationChoice(ISettings settings, ITakeAssociation? association)
    {
        _settings = settings;
        _association = association;
        if (association == null) return;
        var answer = settings.Get(Answer);
        Asking = answer == "ask";
        Enabled = answer == "yes";
        if (Enabled) association.RefreshPath();
    }

    public bool Available => _association != null;
    [ObservableProperty] private bool _asking;
    [ObservableProperty] private bool _enabled;

    [RelayCommand]
    private void Yes()
    {
        if (_association == null || Enabled) return;
        _settings.Set(Answer, "yes");
        Enabled = true;
        Asking = false;
        _association.Enable();
    }

    [RelayCommand]
    private void NotNow()
    {
        if (!Asking) return;
        _settings.Set(Answer, "no");
        Asking = false;
    }

    [RelayCommand]
    private void TurnOff()
    {
        if (!Enabled) return;
        _settings.Set(Answer, "no");
        Enabled = false;
        _association!.Remove();
    }
}
