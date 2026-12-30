using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using CommunityToolkit.Mvvm.Messaging;
using Reyfen.Timbratune.Shared.Platform;
using Reyfen.Timbratune.Shared.Messaging;
using Reyfen.Timbratune.Services;
using Reyfen.Timbratune.Core.Storage.Settings;
using Reyfen.Timbratune.Features.About;
using Reyfen.Timbratune.Features.Import;
using Reyfen.Timbratune.Features.LiveMonitor;
using Reyfen.Timbratune.Features.Record;
using Reyfen.Timbratune.Features.Read;
using Reyfen.Timbratune.Features.PitchMatch;
using Reyfen.Timbratune.Shared;
using Reyfen.Timbratune.Features.TakeDetails;
using Reyfen.Timbratune.Features.TakeLibrary;
using Reyfen.Timbratune.Shared.Navigation;
using Reyfen.Timbratune.Shared.State;

namespace Reyfen.Timbratune.Shell;

/// <summary>
/// App.tsx: the single scrolling page. Places the features (each has its own view model) and
/// fills the record panel's slots; holds the overlay stack (Esc and Android's back close its
/// front), the theme toggle and the start-up.
/// </summary>
public sealed partial class ShellViewModel : ObservableObject
{
    private readonly ITakeCatalog _catalog;
    private readonly IActiveTakeService _activeTake;
    private readonly ISettings _settings;

    public AssociationChoice Association { get; }

    public ShellViewModel(RecordViewModel record, LiveMonitorViewModel liveMonitor, TakeDetailsViewModel details,
        TakeLibraryViewModel library, ImportViewModel import, AboutViewModel about, IOverlayHost overlays,
        ITakeCatalog catalog, IActiveTakeService activeTake, ILiveSession live, ISettings settings,
        PracticeNavigation navigation, IMessenger messenger, PlaybackService playback, ReadViewModel reader, PitchMatchViewModel pitchMatch,
        AssociationChoice association)
    {
        Association = association;
        Navigation = navigation;
        Pitch = pitchMatch;
        Reader = reader;
        Record = record;
        Reader.Start = Record.StartReadingAsync;
        activeTake.Changed += (_, _) =>
        {
            if (navigation.Page == Destination.Read) reader.ShowRecording(activeTake.Active);
        };
        Reader.Stop = () => Record.StopCommand.Execute(null);
        Reader.Retry = () => { if (Record.IsError) Record.RetryCommand.Execute(null); };
        record.PropertyChanged += (_, e) =>
        {
            if (!record.FromRead) return;
            reader.Processing = record.IsAnalyzing;
            reader.Clock = record.IsAnalyzing ? record.AnalyzingPercent : record.ElapsedText;
            reader.RecordingError = record.ErrorDetail;
        };
        live.Started += (_, _) =>
        {
            liveMonitor.Reading = record.FromRead && !reader.Split;
            if (record.FromRead) _saved = null;
        };
        liveMonitor.MetersReady += readings => reader.Meters = readings;
        messenger.Register<ShellViewModel, TakeSaved>(this, (vm, msg) =>
        {
            if (!vm.Record.FromRead) { vm.Library.Emphasize(msg.TakeId); return; }
            vm.Reader.Saved = $"Take #{msg.TakeId}";
            vm._saved = vm.Reader.Split ? null : msg.TakeId;
            vm.Navigation.Unseen = null;
            vm.SavedAt = System.Diagnostics.Stopwatch.GetTimestamp();
            vm.FeedbackChanged?.Invoke();
        });
        navigation.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName != nameof(PracticeNavigation.Page)) return;
            playback.Stop();
            if (navigation.Page == Destination.Analysis) _saved = null;
            if (navigation.Page == Destination.Read) reader.ShowRecording(activeTake.Active, opening: true);
        };
        LiveMonitor = liveMonitor;
        Details = details;
        Library = library;
        Import = import;
        About = about;
        Overlays = overlays;
        _catalog = catalog;
        _activeTake = activeTake;
        _settings = settings;
        record.IdleActions = import;
        record.WindowPicker = liveMonitor;
        record.Footer = import.Status;
        void Sync()
        {
            Record.Importing = Import.IsImporting || Import.ImportCommand.IsRunning;
            Navigation.Locked = Record.Busy || Record.Importing;
            if (Navigation.Locked) playback.Stop();
        }
        record.PropertyChanged += (_, e) => { if (e.PropertyName == nameof(Record.Busy)) Sync(); };
        import.PropertyChanged += (_, _) => Sync();
        import.ImportCommand.PropertyChanged += (_, _) => Sync();
        messenger.Register<ShellViewModel, TakeDeleted>(this, (vm, msg) =>
        {
            if (vm.Reader.Saved == $"Take #{msg.TakeId}") { vm._saved = null; vm.Reader.Saved = null; }
            if (vm.Navigation.Unseen == msg.TakeId) vm.Navigation.Unseen = null;
        });
        ThemeIndex = settings.Get(ShellSettings.Theme) switch { "dark" => 1, "light" => 2, _ => 0 };
        live.Started += (_, _) => IsLive = true;
        live.Ended += (_, _) =>
        {
            IsLive = false;
            if (navigation.Page == Destination.Read) reader.ShowRecording(activeTake.Active);
        };
    }

    public void SetSplit(bool split)
    {
        if (Reader.Split == split) return;
        Reader.Split = split;
        if (IsLive && Record.FromRead) LiveMonitor.Reading = !split;
        if (!split) return;
        _saved = null;
        Navigation.Unseen = null;
    }

    private int? _saved;
    public long SavedAt { get; private set; }
    public event Action? FeedbackChanged;
    public SaveFrame AdvanceFeedback(double ms, bool reduced)
    {
        var frame = SaveFrame.At(ms, reduced || Reader.Split);
        if (_saved != null && frame.ShowDot && Navigation.Page != Destination.Analysis)
            Navigation.Unseen = _saved;
        return frame;
    }
    public PitchMatchViewModel Pitch { get; }
    public ReadViewModel Reader { get; }
    public PracticeNavigation Navigation { get; }
    public RecordViewModel Record { get; }
    public LiveMonitorViewModel LiveMonitor { get; }
    public TakeDetailsViewModel Details { get; }
    public TakeLibraryViewModel Library { get; }
    public ImportViewModel Import { get; }
    public AboutViewModel About { get; }
    public IOverlayHost Overlays { get; }

    /// <summary>A take is being recorded (or analyzed after Stop): the live views replace the take in focus.</summary>
    [ObservableProperty] private bool _isLive;

    /// <summary>First load: the takes, then any audio or .tmbr files dropped into the takes folder.</summary>
    public async Task StartAsync()
    {
        await Reader.LoadAsync();
        _activeTake.SelectLatest();
        await _catalog.ReloadAsync();
        await Import.StartAsync();
    }

    /// <summary>Esc and Android's back: closes what is open over the page, in front first.</summary>
    [RelayCommand]
    private void CloseOverlay() => Navigation.Back();

    [ObservableProperty] private int _themeIndex = -1;
    partial void OnThemeIndexChanged(int value)
    {
        if (value is < 0 or > 2) return;
        var name = value switch { 1 => "dark", 2 => "light", _ => "system" };
        if (Avalonia.Application.Current is { } app) app.RequestedThemeVariant = ShellSettings.VariantOf(name);
        if (_settings.Get(ShellSettings.Theme) != name) _settings.Set(ShellSettings.Theme, name);
    }

    [RelayCommand]
    private void ToggleTheme()
    {
        var app = Avalonia.Application.Current;
        if (app is null) return;
        ThemeIndex = app.ActualThemeVariant == Avalonia.Styling.ThemeVariant.Dark ? 2 : 1;
    }
}
