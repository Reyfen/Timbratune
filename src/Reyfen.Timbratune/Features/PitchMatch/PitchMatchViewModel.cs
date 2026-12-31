using System.Diagnostics;
using Avalonia.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Microsoft.Extensions.DependencyInjection;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Core.Storage.Settings;
using Reyfen.Timbratune.Shared.Navigation;

namespace Reyfen.Timbratune.Features.PitchMatch;

public sealed record PitchLayout(string Name, int Low, int High)
{
    public int ChartLow => Low - 2;
    public int ChartHigh => High + 2;
    public double FloorHz => PitchMatchViewModel.Hertz(ChartLow);
    public double CeilingHz => PitchMatchViewModel.Hertz(ChartHigh);
    public double TargetFraction => (2d / 3) / (ChartHigh - ChartLow);
    public double Position(double hz) => 12 * Math.Log2(CeilingHz / hz) / (ChartHigh - ChartLow);

    public int Columns => (High - Low + 1) / 3;
    public int Midi(int row, int column) => Low + (2-row)*Columns + column;
    public string Ends => $"{PitchMatchViewModel.Note(Low)}–{PitchMatchViewModel.Note(High)}";
}

public sealed partial class PitchMatchViewModel : ObservableObject
{
    public static readonly PitchLayout[] Layouts =
    [
        new("Common", 42, 62), new("Fem", 52, 63), new("Masc", 40, 51),
        new("Fem ext", 50, 70), new("Masc ext", 36, 56)
    ];
    private static readonly string[] Notes = ["C","C♯","D","D♯","E","F","F♯","G","G♯","A","A♯","B"];
    public static double Hertz(int midi) => 440 * Math.Pow(2, (midi - 69) / 12d);
    public static int Nearest(double hz) => (int)Math.Round(69 + 12 * Math.Log2(hz / 440));
    public static double Cents(double hz, double target) => 1200 * Math.Log2(hz / target);
    public static string Note(int midi) => Notes[midi % 12] + (midi / 12 - 1);
    public static string Zone(int midi) => midi switch
    {
        >= 41 and <= 49 => "ZoneMasc", >= 50 and <= 52 => "ZoneNeutral",
        >= 53 and <= 61 => "ZoneFem", _ => "PracticeOutside"
    };
    public static readonly SettingKey<int> RangeKey = new("pitchMatch.range", 0, SettingScope.Device, SettingsJson.Default.Int32);
    public static readonly SettingKey<int> TargetKey = new("pitchMatch.target", 55, SettingScope.Device, SettingsJson.Default.Int32);
    // Keep in SettingsView order. Saved preferences use stable tone IDs.
    private static readonly ReferenceTone[] ToneOrder =
        [ReferenceTone.Wooo, ReferenceTone.Ah, ReferenceTone.BlendedBuzz, ReferenceTone.BrightBuzz];
    public static readonly SettingKey<int> ToneKey = new("pitchMatch.tone", (int)ReferenceTone.Wooo, SettingScope.Device, SettingsJson.Default.Int32);
    private readonly PitchMatchManager _manager;
    private readonly ISettings _settings;
    private readonly IOverlayHost _host;
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromMilliseconds(50) };
    private readonly Stopwatch _clock = new();
    private double _nextText;
    private int _session;
    public IReadOnlyList<TimedValue> Trace { get; private set; } = [];
    public double Time { get; private set; }
    public bool ShowDot { get; private set; }
    public event Action? Changed;
    public bool Active { get; private set; }

    public PitchMatchViewModel(PitchMatchManager manager, ISettings settings, IOverlayHost host)
    {
        _manager = manager;
        _settings = settings;
        _host = host;
        var tone = settings.Get(ToneKey);
        _toneIndex = Math.Max(0, Array.IndexOf(ToneOrder, (ReferenceTone)tone));
        _layout = Layouts[Math.Clamp(settings.Get(RangeKey), 0, Layouts.Length - 1)];
        _target = Math.Clamp(settings.Get(TargetKey), Layout.Low, Layout.High);
        _timer.Tick += (_, _) => Tick();
    }

    private int _toneIndex;
    public int ToneIndex
    {
        get => _toneIndex;
        set
        {
            // Ignore the temporary deselection when the settings view closes.
            if ((uint)value < ToneOrder.Length && SetProperty(ref _toneIndex, value))
                _settings.Set(ToneKey, (int)ToneOrder[value]);
        }
    }

    [ObservableProperty, NotifyPropertyChangedFor(nameof(RangeLabel))] private PitchLayout _layout;
    [ObservableProperty, NotifyPropertyChangedFor(nameof(TargetLabel))] private int _target;
    [ObservableProperty] private bool _held;
    [ObservableProperty] private string _status = "Starting microphone…";
    [ObservableProperty] private string _frequency = "—";
    [ObservableProperty] private string _detected = "";
    [ObservableProperty] private string _difference = "";
    public string RangeLabel => $"{Layout.Name}  {Layout.Ends}";
    public string TargetLabel => $"Target {Note(Target)} · {Hertz(Target):0} Hz";

    public async void Activate()
    {
        if (Active) return;
        Active = true;
        var id = ++_session;
        Trace = []; Time = 0; ShowDot = false;
        _clock.Restart();
        _nextText = 0;
        _timer.Start();
        Status = "Starting microphone…";
        var status = await _manager.StartAsync();
        if (Active && _session == id) Status = status;
    }
    public void Deactivate()
    {
        if (!Active) return;
        ++_session;
        Active = false;
        Held = false;
        _timer.Stop();
        _manager.Stop();
        Trace = []; Time = 0; ShowDot = false;
        Display(null);
    }
    /// <summary>Closes a session whose microphone never opened or went silent (blocked, unplugged, sleep), so the page can start a new one.</summary>
    public void RecoverMicrophone() { if (Active && _manager.LostMicrophone) Deactivate(); }
    public void Choose(PitchLayout range)
    {
        Layout = range;
        Select(Math.Clamp(Target, range.Low, range.High));
        _settings.Set(RangeKey, Array.IndexOf(Layouts, range));
        _host.CloseTop();
    }
    private void Select(int midi)
    {
        Target = midi;
        Changed?.Invoke();
        _settings.Set(TargetKey, midi);
    }
    [RelayCommand] private void Range() { Release(); _host.Push(new PitchRangeViewModel(this, _host)); }

    public async void Hold(int midi)
    {
        if (!Active || _host.IsOpen || !IsInRange(midi)) return;
        if (Held) Release();
        Select(midi);
        Held = true;
        Display(Hertz(midi));
        Changed?.Invoke();
        if (!await _manager.PlayAsync(Hertz(midi), ToneOrder[ToneIndex]) && Active && Held && Target == midi)
            Status = "Reference audio unavailable";
    }
    private bool IsInRange(int midi) => midi >= Layout.Low && midi <= Layout.High;
    public void Release()
    {
        if (!Held) return;
        Held = false;
        _manager.Release();
        _nextText = 0;
        Display(null);
        Changed?.Invoke();
    }
    private void Tick()
    {
        var frame = _manager.Frame;
        // A rolling estimate revises earlier samples, so replace the line atomically.
        bool showDot = !Held && frame.Current.HasValue;
        bool changed = !ReferenceEquals(Trace, frame.Line) || Time != frame.Time || ShowDot != showDot;
        Trace = frame.Line;
        Time = frame.Time;
        ShowDot = showDot;
        double now = _clock.Elapsed.TotalSeconds;
        if (!Held && now >= _nextText)
        {
            _nextText = (now - _nextText >= .2 ? now : _nextText) + .2;
            Display(frame.Current);
        }
        if (changed) Changed?.Invoke();
    }
    private void Display(double? hz)
    {
        Frequency = hz?.ToString("0") ?? "—";
        Detected = hz.HasValue ? Note(Nearest(hz.Value)) : "";
        if (Held) Difference = "Release to match";
        else if (hz == null) Difference = Status == "Listening" ? "No pitch" : "";
        else
        {
            var cents = Math.Round(Cents(hz.Value, Hertz(Target)));
            Difference = cents == 0 ? "On pitch" : $"{Math.Abs(cents):0} cents {(cents > 0 ? "high" : "low")}";
        }
    }
}

public sealed partial class PitchRangeViewModel(PitchMatchViewModel pitch, IOverlayHost host) : ObservableObject
{
    public PitchMatchViewModel Pitch => pitch;
    [RelayCommand] private void Close() => host.Close(this);
}

public static class PitchMatchFeature
{
    public static IServiceCollection AddPitchMatchFeature(this IServiceCollection services)
    {
        services.AddSingleton<ISettingKey>(PitchMatchViewModel.RangeKey);
        services.AddSingleton<ISettingKey>(PitchMatchViewModel.TargetKey);
        services.AddSingleton<ISettingKey>(PitchMatchViewModel.ToneKey);
        services.AddSingleton<PitchMatchManager>();
        services.AddSingleton<PitchMatchViewModel>();
        return services;
    }
}
