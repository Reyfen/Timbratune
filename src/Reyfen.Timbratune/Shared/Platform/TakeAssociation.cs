using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Reyfen.Timbratune.Core.Storage.Settings;

namespace Reyfen.Timbratune.Shared.Platform;

public interface ITakeAssociation
{
    void Enable();
    void RefreshPath();
    void Remove();
}

/// <summary>The question to show on this press of Import: with "Not now", or the last one without it.</summary>
public enum AssociationQuestion { None, Ask, Last }

/// <summary>
/// Whether .tmbr files open with this app. Asked on the 1st, 3rd and 10th press of Import until
/// answered "Yes" or "Never"; Settings changes it at any time.
/// </summary>
public sealed partial class AssociationChoice : ObservableObject
{
    public static readonly SettingKey<string> Answer =
        new("shell.tmbr", "ask", SettingScope.Device, SettingsJson.Default.String);

    /// <summary>Presses of Import counted while the answer was still open.</summary>
    public static readonly SettingKey<int> Imports =
        new("shell.tmbrImports", 0, SettingScope.Device, SettingsJson.Default.Int32);

    private readonly ISettings _settings;
    private readonly ITakeAssociation? _association;

    public AssociationChoice(ISettings settings, ITakeAssociation? association)
    {
        _settings = settings;
        _association = association;
        if (association == null) return;
        Enabled = settings.Get(Answer) == "yes";
        if (Enabled) association.RefreshPath();
    }

    public bool Available => _association != null;
    [ObservableProperty] private bool _enabled;

    /// <summary>Counts a press of Import and says what to ask before the file picker.</summary>
    public AssociationQuestion CountImport()
    {
        if (_association == null || _settings.Get(Answer) != "ask") return AssociationQuestion.None;
        var count = _settings.Get(Imports);
        if (count >= 10) return AssociationQuestion.None;
        _settings.Set(Imports, ++count);
        return count switch
        {
            1 or 3 => AssociationQuestion.Ask,
            10 => AssociationQuestion.Last,
            _ => AssociationQuestion.None,
        };
    }

    [RelayCommand]
    private void Yes()
    {
        if (_association == null || Enabled) return;
        _settings.Set(Answer, "yes");
        Enabled = true;
        _association.Enable();
    }

    [RelayCommand]
    private void Never()
    {
        if (_association != null && !Enabled) _settings.Set(Answer, "no");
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
