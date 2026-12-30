using System.Collections.ObjectModel;
using Reyfen.Timbratune.Core.Storage.Settings;
using CommunityToolkit.Mvvm.Input;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Messaging;
using Microsoft.Extensions.DependencyInjection;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Services;
using Reyfen.Timbratune.Shared.Messaging;
using Reyfen.Timbratune.Shared.Navigation;
using Reyfen.Timbratune.Shared.Platform;
using Reyfen.Timbratune.Shared.State;

namespace Reyfen.Timbratune.Features.TakeLibrary;

/// <summary>The takes on disk, as the cards need them: the audio file to play and its waveform.</summary>
public sealed class TakeLibraryManager(DataPaths paths, RecordingStore store)
{
    /// <summary>The take's audio file, when it is there.</summary>
    public string? AudioPathOf(Recording take) => paths.Resolve(take.Audio) is { } path && File.Exists(path) ? path : null;

    public static long Bytes(RecordingStore store, Recording take)
    {
        try { return new DirectoryInfo(store.FolderOf(take)).EnumerateFiles().Sum(f => f.Length); }
        catch (Exception) { return 0; }
    }
    public Task<long[]> SizesAsync(Recording[] items) => Task.Run(() => items.Select(t => Bytes(store, t)).ToArray());
    public Task<SpeechSummary?> SpeechAsync(Recording take) => Task.Run(() =>
    {
        if (store.LoadDetail(take) is not { } detail) return null;
        // The Analysis screen rebuilds missing speech ranges on older takes too.
        return detail.Speech ?? (store.LoadSeries(take) is { } series
            ? SpeechStatistics.Summarize(series, detail) : null);
    });

    /// <summary>The waveform's peaks (400 bins), read off the UI thread.</summary>
    public Task<float[]> PeaksAsync(string audioPath) => Task.Run(() => WaveformPeaks.FromWav(audioPath, 400));
}

/// <summary>
/// The takes: the switcher's chips ("viewing: #3 · …") and the cards in Saved takes,
/// newest first. Picking one shows it above (<see cref="IActiveTakeService"/>).
/// </summary>
public sealed partial class TakeLibraryViewModel : ObservableObject, ISecondaryPage
{
    public static readonly SettingKey<string> DensityKey = new("library.view", "Full", SettingScope.Device, SettingsJson.Default.String);
    private readonly ISettings _settings;
    private readonly ITakeBatch _batch;
    private readonly PracticeNavigation _navigation;
    private readonly IOverlayHost _host;
    private readonly HashSet<int> _selected = [];
    private readonly IReadOnlyList<MetricInfo> _primary;
    private readonly ITakeCatalog _catalog;
    private readonly IActiveTakeService _active;
    private readonly PlaybackService _playback;
    private readonly ITakeActionsLauncher _actions;
    private readonly IPlatformInfo _platform;
    private readonly TakeLibraryManager _manager;
    private readonly IReadOnlyList<MetricInfo> _chips;

    public TakeLibraryViewModel(ITakeCatalog catalog, IActiveTakeService active, PlaybackService playback,
        ITakeActionsLauncher actions, IPlatformInfo platform, TakeLibraryManager manager, IMessenger messenger, MetricRegistry registry,
        ISettings settings, ITakeBatch batch, IOverlayHost host, PracticeNavigation navigation)
    {
        _settings = settings;
        _batch = batch;
        _host = host;
        _navigation = navigation;
        _density = Math.Max(0, Array.IndexOf(Densities, settings.Get(DensityKey)));
        _primary = new[] { "size", "perceived_weight", "pitch", "pitch_sd" }
            .Select(name => registry.Metrics.FirstOrDefault(m => m.Info.Name == name)?.Info)
            .OfType<MetricInfo>().ToArray();
        navigation.OpenLibrary = Open;
        _chips = registry.Metrics.Select(m => m.Info).Where(m => m.Chip is not null).ToList();
        _catalog = catalog;
        _active = active;
        _playback = playback;
        _actions = actions;
        _platform = platform;
        _manager = manager;
        catalog.Changed += (_, _) => Rebuild();
        active.Changed += (_, _) =>
        {
            if (_playback.CurrentPath != null && Items.Any(card =>
                card.Id != _active.Active?.Id && card.AudioPath == _playback.CurrentPath)) _playback.Stop();
            MarkActive();
        };
        messenger.Register<TakeLibraryViewModel, TakeActionStatus>(this, (vm, status) =>
        {
            foreach (var card in vm.Items)
                if (card.Id == status.TakeId) card.Apply(status);
        });
    }

    /// <summary>Newest first, shared by the switcher and Saved takes.</summary>
    public ObservableCollection<TakeCardViewModel> Items { get; } = [];

    public string Usage => $"{Items.Count} {(Items.Count == 1 ? "take" : "takes")} · {Items.Sum(c => c.Bytes) / 1e6:0.##} MB";
    private static readonly string[] Densities = ["Full", "Medium", "Minimized"];
    [ObservableProperty] private int _density;
    [ObservableProperty] private string? _message;
    [ObservableProperty] private bool _selecting;
    [ObservableProperty] private string _selectionInfo = "";
    public event Action? RowsChanged;
    partial void OnDensityChanged(int value)
    {
        if (value is < 0 or > 2) return;
        if (value != 0 && _playback.IsPlaying) _playback.Pause();
        _settings.Set(DensityKey, Densities[value]);
        foreach (var card in Items) card.Density = value;
        RowsChanged?.Invoke();
    }

    public event Action<int>? Highlight;
    public void Emphasize(int id) => Highlight?.Invoke(id);
    public void Open(int? id = null)
    {
        if (_navigation.Locked) return;
        Message = null;
        _host.Push(this);
        if (id is int key) Toggle(key);
    }
    public bool Back()
    {
        if (!Selecting) return false;
        _selected.Clear();
        RefreshSelection();
        return true;
    }
    public void Leaving() { _playback.Stop(); Back(); }
    public void Toggle(int id)
    {
        if (_playback.IsPlaying) _playback.Pause();
        if (!_selected.Add(id)) _selected.Remove(id);
        RefreshSelection();
    }
    public bool? AllSelected
    {
        get => !Selecting ? false : _selected.Count == Items.Count ? true : null;
        set
        {
            if (!Selecting || value == null || value == AllSelected) return;
            if (value.Value) _selected.UnionWith(Items.Select(card => card.Id));
            else _selected.Clear();
            RefreshSelection();
        }
    }

    private void RefreshSelection()
    {
        Selecting = _selected.Count > 0;
        long bytes = 0;
        foreach (var card in Items)
        {
            card.Selecting = Selecting;
            card.Checked = _selected.Contains(card.Id);
            if (card.Checked) bytes += card.Bytes;
        }
        OnPropertyChanged(nameof(AllSelected));
        SelectionInfo = $"{_selected.Count} selected · {bytes / 1e6:0.##} MB";
    }
    public void Tap(TakeCardViewModel card)
    {
        if (Selecting) { Toggle(card.Id); return; }
        _active.Select(card.Id);
        _navigation.Visit(Destination.Analysis);
    }
    [RelayCommand] private void Close() => _navigation.Back();
    [RelayCommand] private void Delete() => ReviewBatch(false);
    [RelayCommand] private void Share() => ReviewBatch(true);
    private void ReviewBatch(bool share)
    {
        if (!Selecting) return;
        var chosen = Items.Where(c => _selected.Contains(c.Id)).ToArray();
        var ids = chosen.Select(c => c.Id).ToArray();
        var summary = SelectionInfo + "\n\n" + string.Join("\n", chosen.Select(c => c.Heading));
        if (share && chosen.Any(c => c.Recording.Reading != null))
            summary += "\n\nTimbratune files (.tmbr) include the reading title and full text. WAV files contain audio only.";
        if (!share) summary += "\n\nThis permanently removes the selected recordings and their analyses. Your reading texts stay saved.";
        _host.Push(new Review(_host, share ? "Share takes" : $"Delete {ids.Length} {(ids.Length == 1 ? "take" : "takes")}?", summary, share,
            async archives =>
            {
                if (share) { await _batch.ShareAsync(ids, archives); return; }
                var failures = await _batch.DeleteAsync(ids);
                _selected.IntersectWith(failures);
                Message = failures.Count == 0 ? null : "Could not delete " + string.Join(", ",
                    chosen.Where(c => failures.Contains(c.Id)).Select(c => c.Recording.DisplayId));
                RefreshSelection();
            }));
    }
    public TakeCardViewModel? ActiveCard => Items.FirstOrDefault(c => c.IsActive);
    public int? ActiveId => _active.Active?.Id;
    public bool ShowSwitcher => Items.Count > 1;
    public bool NoRecordings => Items.Count == 0;

    /// <summary>What went wrong reading the takes folder, if anything.</summary>
    public string? LoadError => _catalog.LoadError;

    public bool HasLoadError => LoadError is not null;

    /// <summary>Anything to show above the take (an error or the switcher): otherwise the area takes no space.</summary>
    public bool ShowsTop => ShowSwitcher || HasLoadError;

    private void Rebuild()
    {
        foreach (var card in Items) card.Dispose();
        Items.Clear();
        var takes = _catalog.Takes;
        var latestId = _catalog.Latest?.Id;
        for (var i = takes.Count - 1; i >= 0; i--)
        {
            var r = takes[i];
            Items.Add(new TakeCardViewModel(r, _manager.AudioPathOf(r), r.Id == latestId, _playback, _actions, _platform.CanShare,
                card => _active.Select(card.Id), _manager.PeaksAsync, _chips)
                { Library = this, Density = Density, LoadSpeech = _manager.SpeechAsync, Primary = _primary });
        }
        _selected.IntersectWith(Items.Select(c => c.Id));
        RefreshSelection();
        RowsChanged?.Invoke();
        _ = LoadSizesAsync(Items.ToArray());
        OnPropertyChanged(nameof(Usage));
        OnPropertyChanged(nameof(ShowSwitcher));
        OnPropertyChanged(nameof(NoRecordings));
        OnPropertyChanged(nameof(LoadError));
        OnPropertyChanged(nameof(HasLoadError));
        OnPropertyChanged(nameof(ShowsTop));
        MarkActive();
    }

    private async Task LoadSizesAsync(TakeCardViewModel[] cards)
    {
        var sizes = await _manager.SizesAsync(cards.Select(c => c.Recording).ToArray());
        for (var i = 0; i < sizes.Length; i++) cards[i].Bytes = sizes[i];
        OnPropertyChanged(nameof(Usage));
        RefreshSelection();
    }

    private void MarkActive()
    {
        var active = _active.Active?.Id;
        foreach (var card in Items) card.IsActive = card.Id == active;
        OnPropertyChanged(nameof(ActiveId));
        OnPropertyChanged(nameof(ActiveCard));
    }
}

public static class TakeLibraryFeature
{
    public static IServiceCollection AddTakeLibraryFeature(this IServiceCollection services)
    {
        services.AddSingleton<ISettingKey>(TakeLibraryViewModel.DensityKey);
        services.AddSingleton<TakeLibraryManager>();
        services.AddSingleton<TakeLibraryViewModel>();
        return services;
    }
}
