using System.ComponentModel;
using Reyfen.Timbratune.Core.Domain;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Services;
using Reyfen.Timbratune.Shared.Messaging;
using Reyfen.Timbratune.Shared.Navigation;
using static Reyfen.Timbratune.Core.Domain.Zones;

namespace Reyfen.Timbratune.Features.TakeLibrary;

/// <summary>A chip on a take's card: the value, and what it is ("pitch Hz").</summary>
public sealed record TakeChip(string Value, string Label);

/// <summary>One saved take, including its on-demand waveform and speech readings.</summary>
public sealed partial class TakeCardViewModel : ObservableObject, IDisposable
{
    private readonly PlaybackService _playback;
    private readonly ITakeActionsLauncher _actions;
    private readonly Action<TakeCardViewModel> _select;

    /// <param name="audioPath">The take's audio file, when it is there.</param>
    /// <param name="canShare">The platform has a share sheet (Android): the card shows a share button instead of 💾.</param>
    /// <param name="loadPeaks">Reads the waveform's peaks from the audio file (off the UI thread).</param>
    /// <param name="chips">The metrics with a <see cref="MetricInfo.Chip"/>, in registry order.</param>
    public TakeCardViewModel(Recording r, string? audioPath, bool isLatest, PlaybackService playback,
        ITakeActionsLauncher actions, bool canShare, Action<TakeCardViewModel> select, Func<string, Task<float[]>> loadPeaks,
        IReadOnlyList<MetricInfo> chips)
    {
        Chips = chips.Select(m => ChipFor(m, r)).OfType<TakeChip>().ToList();
        Recording = r;
        AudioPath = audioPath;
        IsLatest = isLatest;
        CanShare = canShare;
        _playback = playback;
        _actions = actions;
        _select = select;
        _playback.PropertyChanged += OnPlaybackChanged;
        _loadPeaks = loadPeaks;
    }

    internal static TakeChip? ChipFor(MetricInfo metric, Recording recording)
    {
        var chip = metric.Chip!;
        var value = metric.Take?.Invoke(recording);
        if (metric.Name == "perceived_weight")
        {
            var zone = ZoneOf(metric.Zones!, value);
            return zone == null ? null : new(Shared.PracticeMetrics.CardNumber(value), $"{chip.Label} · {zone.Name}");
        }
        var label = metric.Name == "pitch_sd" && !recording.Pitch.HasLocalMovementAnalysis
            ? "take SD Hz" : chip.Label;
        return new(chip.Text?.Invoke(recording) ?? Fmt(value), label);
    }

    public Recording Recording { get; }
    private readonly Func<string, Task<float[]>> _loadPeaks;
    private static readonly SemaphoreSlim Reads = new(2);
    private bool _speechLoaded, _loading, _visible, _disposed;
    public TakeLibraryViewModel? Library { get; init; }
    public Func<Recording, Task<SpeechSummary?>>? LoadSpeech { get; init; }
    public IReadOnlyList<MetricInfo> Primary { get; init; } = [];
    [ObservableProperty] private bool _selecting;
    [ObservableProperty] private bool _checked;
    [ObservableProperty, NotifyPropertyChangedFor(nameof(Full), nameof(Detailed))] private int _density;
    [ObservableProperty, NotifyPropertyChangedFor(nameof(Metadata))] private long _bytes;
    [ObservableProperty] private double?[] _readings = new double?[4];
    public bool Full => Density == 0;
    public bool Detailed => Density < 2;
    public string Heading => Recording.Heading;
    public string Metadata
    {
        get
        {
            string stamp = Recording.Date;
            if (DateTimeOffset.TryParse(Recording.RecordedAt, out var time))
            {
                var local = time.LocalDateTime;
                var day = local.Date == DateTime.Today ? "Today" : local.Date == DateTime.Today.AddDays(-1)
                    ? "Yesterday" : local.ToShortDateString();
                stamp = $"{day} · {local:t}";
            }
            return $"{stamp} · {Bytes / 1e6:0.##} MB";
        }
    }
    public string Duration => Recording.DurationS is double seconds && double.IsFinite(seconds) && seconds is >= 0 and < 1e9
        ? Clock(TimeSpan.FromSeconds(seconds)) : "—";
    private static string Clock(TimeSpan t) => t.TotalHours >= 1 ? $"{(int)t.TotalHours}:{t.Minutes:00}:{t.Seconds:00}" : $"{t.Minutes}:{t.Seconds:00}";
    public string Elapsed => Clock(IsCurrent ? _playback.Position : TimeSpan.Zero);

    partial void OnDensityChanged(int value)
    {
        if (value != 0 && !IsActive) Peaks = null;
        if (_visible) Show(true);
    }

    public void Show(bool visible)
    {
        _visible = visible;
        if (!visible) { if (!IsActive) Peaks = null; return; }
        if (Detailed && !_loading) _ = LoadVisibleAsync();
    }

    private bool NeedsWaveform => IsActive || (_visible && Full);
    partial void OnIsActiveChanged(bool value)
    {
        if (!NeedsWaveform) Peaks = null;
        else if (!_loading && Peaks == null) _ = LoadVisibleAsync();
    }

    private async Task LoadVisibleAsync()
    {
        _loading = true;
        await Reads.WaitAsync();
        try
        {
            if (_visible && Detailed && !_speechLoaded)
            {
                SpeechSummary? speech = null;
                try { if (LoadSpeech != null) speech = await LoadSpeech(Recording); }
                catch (Exception) { /* Legacy takes can lack readable detail. */ }
                Readings = Primary.Select(m => Shared.PracticeMetrics.Reported(m, Recording, speech)).ToArray();
                _speechLoaded = true;
            }
            if (!_disposed && NeedsWaveform && Peaks == null && AudioPath != null)
            {
                var peaks = await _loadPeaks(AudioPath);
                if (NeedsWaveform) Peaks = peaks;
            }
        }
        catch (Exception) { Peaks = null; }
        finally { Reads.Release(); _loading = false; }
    }
    public int Id => Recording.Id;
    public string Label => Recording.Label;
    public string PickerText => $"{Heading}{(IsLatest ? " 🌟" : "")}";
    public string DateLine => $"{Recording.Date} · {Fmt(Recording.DurationS, "s")}";
    public bool IsLatest { get; }
    public string? Note => string.IsNullOrWhiteSpace(Recording.Note) ? null : "📝 " + Recording.Note;
    public bool HasNote => Note is not null;

    public IReadOnlyList<TakeChip> Chips { get; }

    public string? AudioPath { get; }
    public bool HasAudio => AudioPath is not null;

    [ObservableProperty] private float[]? _peaks;
    [ObservableProperty] private bool _isActive;

    /// <summary>
    /// The platform has a share sheet (Android): the card shows a share button instead of 💾, and
    /// its choices hand the audio / data to another app instead of saving them to a folder.
    /// </summary>
    public bool CanShare { get; }
    public bool CanSave => !CanShare;

    /// <summary>A .tmbr export is being prepared or written (an older take is analyzed first).</summary>
    [ObservableProperty, NotifyPropertyChangedFor(nameof(SaveTip))] private bool _isExporting;

    /// <summary>The last action's outcome ("exported to …" / "couldn't export …"); null = nothing to say.</summary>
    [ObservableProperty, NotifyPropertyChangedFor(nameof(HasExportStatus))] private string? _exportStatus;

    public bool HasExportStatus => ExportStatus is not null;
    public string SaveTip => IsExporting ? "exporting…" : CanShare ? "share this take" : "save or export this take";

    public bool IsCurrent => AudioPath is not null && _playback.CurrentPath == AudioPath;
    public bool IsPlaying => IsCurrent && _playback.IsPlaying;
    // Plain glyphs, not emoji: ⏸ renders as a colour-emoji box on Windows.
    public string PlayGlyph => IsPlaying ? "❚❚" : "▶";
    public double Progress => IsCurrent ? _playback.Progress : 0;

    public string TimeText
    {
        get
        {
            var total = IsCurrent && _playback.Duration > TimeSpan.Zero
                ? _playback.Duration
                : TimeSpan.FromSeconds(Recording.DurationS ?? 0);
            var pos = IsCurrent ? _playback.Position : TimeSpan.Zero;
            return $"{pos:m\\:ss} / {total:m\\:ss}";
        }
    }

    /// <summary>What an action on this take reports (TakeActions, through a message).</summary>
    public void Apply(TakeActionStatus status)
    {
        IsExporting = status.Busy;
        ExportStatus = status.Text;
    }

    /// <summary>Shows this take above (the switcher's chip, or a click on the card).</summary>
    [RelayCommand]
    private void Select() => _select(this);

    [RelayCommand]
    private void PlayPause()
    {
        if (AudioPath is not null) _playback.Toggle(AudioPath);
    }

    [RelayCommand]
    private void Seek(double fraction)
    {
        if (AudioPath is not null) _playback.Seek(AudioPath, fraction);
    }

    [RelayCommand] private void OpenSaveMenu() => _actions.OpenSaveMenu(Id);

    [RelayCommand] private void StartRename() => _actions.OpenRename(Id);

    [RelayCommand] private void AskDelete() => _actions.OpenDelete(Id);

    private void OnPlaybackChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (sender is PlaybackService service && service.CurrentPath != AudioPath && !_wasCurrent) return;
        _wasCurrent = IsCurrent;
        OnPropertyChanged(nameof(Elapsed));
        OnPropertyChanged(nameof(IsCurrent));
        OnPropertyChanged(nameof(IsPlaying));
        OnPropertyChanged(nameof(PlayGlyph));
        OnPropertyChanged(nameof(Progress));
        OnPropertyChanged(nameof(TimeText));
    }

    private bool _wasCurrent;
    public void Dispose()
    {
        _disposed = true;
        _visible = false;
        IsActive = false;
        _playback.PropertyChanged -= OnPlaybackChanged;
    }
}
