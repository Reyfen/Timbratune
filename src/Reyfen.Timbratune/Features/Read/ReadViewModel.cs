using Reyfen.Timbratune.Services;
using Reyfen.Timbratune.Core.Models;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Microsoft.Extensions.DependencyInjection;
using Reyfen.Timbratune.Core.Storage.Settings;
using Reyfen.Timbratune.Shared.Navigation;
using Reyfen.Timbratune.Shared.State;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Features.Read;

public sealed partial class ReadViewModel : ObservableObject
{
    private readonly ReadingManager _manager;
    private readonly ISettings _settings;
    private readonly IOverlayHost _host;
    private Book _book = new([], [], null);
    private static readonly SettingKey<int> Size = new("read.size", 2, SettingScope.Device, SettingsJson.Default.Int32);
    public static readonly int[] Sizes = [15, 18, 21, 24, 28, 33, 39];
    [ObservableProperty] private int _step;
    [ObservableProperty] private bool _sizing;
    [ObservableProperty, NotifyPropertyChangedFor(nameof(ShowMeters))] private bool _live;
    [ObservableProperty, NotifyPropertyChangedFor(nameof(ShowMeters))] private bool _split;
    public bool ShowMeters => Live && !Split;
    [ObservableProperty] private bool _busy;
    [ObservableProperty] private bool _ready;
    [ObservableProperty] private string? _error;
    [ObservableProperty, NotifyPropertyChangedFor(nameof(HasText))] private Passage? _current;
    [ObservableProperty] private MeterReading[] _meters = new MeterReading[4];
    [ObservableProperty, NotifyPropertyChangedFor(nameof(HasSaved))] private string? _saved;
    public bool HasSaved => Saved != null;
    public bool HasText => Current != null;
    public IReadOnlyList<Passage> Presets => ReadingManager.Presets;
    public IReadOnlyList<Passage> Personal => _book.Personal;
    public PracticeNavigation Navigation { get; }
    public Func<ReadingSnapshot, Task>? Start { get; set; }
    public Action? Stop { get; set; }
    public Action? Retry { get; set; }
    [ObservableProperty] private string _clock = "0:00";
    [ObservableProperty] private bool _processing;
    [ObservableProperty] private string? _recordingError;
    public event Action? ResetPosition;

    public ReadViewModel(ReadingManager manager, ISettings settings, IOverlayHost host,
        PracticeNavigation navigation, ILiveSession session)
    {
        _manager = manager;
        _settings = settings;
        _host = host;
        Navigation = navigation;
        _step = Math.Clamp(settings.Get(Size), 0, 6);
        session.Started += (_, _) =>
        {
            if (navigation.Page != Destination.Read) return;
            Meters = new MeterReading[4];
            Sizing = false;
            Saved = null;
            Live = true;
        };
        session.Ended += (_, _) => Live = false;
    }

    partial void OnStepChanged(int value)
    {
        if (value is >= 0 and < 7) _settings.Set(Size, value);
    }
    public async Task LoadAsync()
    {
        try { Apply(await _manager.LoadAsync()); Ready = true; Error = null; }
        catch (Exception ex) { Error = $"Could not load texts. {ex.Message}"; }
    }

    private (int? Id, ReadingSnapshot? Text) _source;
    private Passage? _recorded;
    public Passage? Recorded => _recorded != null && !Presets.Concat(Personal).Any(p =>
        p.Title == _recorded.Title && p.Body == _recorded.Body) ? _recorded : null;

    // A snapshot belongs to its recording. Never replace a personal text on import.
    // Once the user chooses another passage, a catalog refresh must respect that choice.
    public void ShowRecording(Recording? take, bool opening = false)
    {
        if (Live || Busy || (!opening && _source == (take?.Id, take?.Reading))) return;
        _source = (take?.Id, take?.Reading);
        var previous = _recorded;
        _recorded = null;
        var available = Presets.Concat(Personal);
        if (take?.Reading is { } saved && !string.IsNullOrWhiteSpace(saved.Title) &&
            !string.IsNullOrWhiteSpace(saved.Text))
        {
            _recorded = new Passage($"take:{take.Id}", saved.Title, saved.Text);
            var match = available.FirstOrDefault(x => x.Title == saved.Title && x.Body == saved.Text);
            if (Current?.Title == saved.Title && Current.Body == saved.Text)
            {
                Current = match ?? _recorded;
                return;
            }
            Current = match ?? _recorded;
        }
        else if (previous != null && Current == previous)
            Current = available.FirstOrDefault(x => x.Id == _book.Active) ?? available.FirstOrDefault();
        else return;
        Saved = null;
        ResetPosition?.Invoke();
    }

    private void Apply(Book next, bool keepSnapshot = false)
    {
        // Older libraries could hide presets. Keep reading their format but always offer the built-ins.
        _book = next with { Hidden = [] };
        var all = Presets.Concat(Personal);
        if (!keepSnapshot || Current != Recorded)
            Current = all.FirstOrDefault(x => x.Id == next.Active) ?? all.FirstOrDefault();
        OnPropertyChanged(nameof(Presets));
        OnPropertyChanged(nameof(Personal));
    }
    private async Task CommitAsync(Book next, bool keepSnapshot = false)
    {
        if (Busy || !Ready) throw new InvalidOperationException("The text library is unavailable.");
        Busy = true;
        try
        {
            await _manager.SaveAsync(next);
            var prior = Current?.Id;
            Apply(next, keepSnapshot);
            if (Current?.Id != prior) { Saved = null; ResetPosition?.Invoke(); }
        }
        finally { Busy = false; }
    }

    public async Task SelectAsync(Passage text)
    {
        if (text == Recorded)
        {
            Current = text;
            Saved = null;
            ResetPosition?.Invoke();
            return;
        }
        await CommitAsync(_book with { Active = text.Id });
        ResetPosition?.Invoke();
    }
    public async Task SaveAsync(Passage? original, string title, string body)
    {
        title = title.Trim();
        body = body.Trim();
        if (title.Length is 0 or > 80 || body.Length == 0) throw new ArgumentException("Enter both a title and a passage.");
        var copy = !Personal.Any(p => p.Id == original?.Id);
        var edited = new Passage(copy ? Guid.NewGuid().ToString("N") : original!.Id, title, body);
        Passage[] texts = copy ? [..Personal, edited] : Personal.Select(t => t.Id == edited.Id ? edited : t).ToArray();
        await CommitAsync(_book with { Personal = texts, Active = edited.Id });
        ResetPosition?.Invoke();
    }
    public Task DeleteAsync(HashSet<string> ids)
    {
        var kept = Personal.Where(t => !ids.Contains(t.Id)).ToArray();
        if (kept.Length == Personal.Count) return Task.CompletedTask;
        var active = Current == Recorded ? _book.Active : Current?.Id;
        if (Personal.Any(t => t.Id == active && ids.Contains(t.Id))) active = null;
        return CommitAsync(_book with { Personal = kept, Active = active }, keepSnapshot: true);
    }
    [RelayCommand] private void Texts() => _host.Push(new TextLibraryViewModel(this, _host));
    [RelayCommand] private void Edit() => _host.Push(new EditorViewModel(this, _host, Current));
    [RelayCommand] private void Resize() => Sizing = !Sizing;
    [RelayCommand] private async Task CaptureAsync()
    {
        if (Live) { if (!Processing) Stop?.Invoke(); return; }
        if (Busy || Navigation.Locked || Current == null || Start == null) return;
        Retry?.Invoke();
        await Start(new ReadingSnapshot(Current.Title, Current.Body));
    }
    public static void Register(IServiceCollection services)
    {
        services.AddSingleton<ISettingKey>(Size);
        services.AddSingleton<ReadingManager>();
        services.AddSingleton<ReadViewModel>();
    }
}

public sealed partial class TextLibraryViewModel(ReadViewModel reader, IOverlayHost host) : ObservableObject, ISecondaryPage
{
    public ReadViewModel Reader => reader;
    private readonly HashSet<string> _ids = [];
    [ObservableProperty] private bool _selecting;
    [ObservableProperty] private string? _error;
    public string Hint => Selecting ? $"{_ids.Count} selected" :
        reader.Personal.Count == 0 ? "Tap to open" : "Tap to open · Hold to select";
    public bool? AllSelected
    {
        get => !Selecting ? false : _ids.Count == reader.Personal.Count ? true : null;
        set
        {
            if (!Selecting || value == null || value == AllSelected) return;
            if (value.Value) _ids.UnionWith(reader.Personal.Select(t => t.Id));
            else _ids.Clear();
            Update();
        }
    }
    public event Action? Refresh;
    public bool Contains(string id) => _ids.Contains(id);
    private void Update()
    {
        Selecting = _ids.Count > 0;
        OnPropertyChanged(nameof(AllSelected));
        OnPropertyChanged(nameof(Hint));
        Refresh?.Invoke();
    }
    public void Toggle(Passage passage)
    {
        if (!reader.Personal.Contains(passage)) return;
        if (!_ids.Add(passage.Id)) _ids.Remove(passage.Id);
        Update();
    }
    public async Task PickAsync(Passage passage)
    {
        if (Selecting) { Toggle(passage); return; }
        try { await reader.SelectAsync(passage); host.Close(this); }
        catch (Exception e) { Error = e.Message; }
    }
    public bool Back()
    {
        if (reader.Busy) return true;
        if (!Selecting) return false;
        _ids.Clear(); Update(); return true;
    }
    [RelayCommand] private void Close() => reader.Navigation.Back();
    [RelayCommand] private void Create() => host.Push(new EditorViewModel(reader, host, null));
    [RelayCommand] private void Delete()
    {
        var chosen = reader.Personal.Where(t => _ids.Contains(t.Id)).ToArray();
        if (chosen.Length == 0) return;
        var ids = chosen.Select(t => t.Id).ToHashSet();
        var titles = chosen.Select(t => t.Title);
        host.Push(new Review(host, $"Delete {ids.Count} {(ids.Count == 1 ? "text" : "texts")}?",
            string.Join("\n", titles) + "\n\nPersonal texts are deleted permanently. Your recordings stay saved.",
            false, async _ => { await reader.DeleteAsync(ids); _ids.Clear(); Update(); }));
    }
}

public sealed partial class EditorViewModel(ReadViewModel reader, IOverlayHost host, Passage? original) : ObservableObject, ISecondaryPage
{
    [ObservableProperty] private string _title = original?.Title ?? "";
    [ObservableProperty] private string _body = original?.Body ?? "";
    [ObservableProperty] private string? _error;
    public string Heading => original == null ? "New text" : "Edit text";
    public string Submit => original == null ? "Save text" : reader.Personal.Contains(original) ? "Save changes" : "Save a copy";
    public event Action<bool>? FocusMissing;
    public bool Back() => reader.Busy;
    [RelayCommand] private void Cancel() { if (!reader.Busy) host.Close(this); }
    [RelayCommand] private async Task SaveAsync()
    {
        try
        {
            await reader.SaveAsync(original, Title, Body);
            host.Close(this);
            if (host.Top is TextLibraryViewModel list) host.Close(list);
        }
        catch (Exception ex)
        {
            Error = ex.Message;
            if (ex is ArgumentException) FocusMissing?.Invoke(string.IsNullOrWhiteSpace(Title));
        }
    }
}

public static class ReadFeature
{
    public static IServiceCollection AddReadFeature(this IServiceCollection services)
    {
        ReadViewModel.Register(services);
        return services;
    }
}
