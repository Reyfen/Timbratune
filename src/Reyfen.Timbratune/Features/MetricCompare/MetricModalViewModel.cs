using System.ComponentModel;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Domain;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Services;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Features.MetricCompare;

/// <summary>
/// MetricModal.tsx: a metric's reference scale with every take (dots in
/// lanes above the band) and — for gendered metrics — the real reference
/// voices (ticks below). Clicking anything with audio plays it here.
/// </summary>
public sealed partial class MetricModalViewModel : ObservableObject, IDisposable
{
    private readonly PlaybackService _playback;
    private readonly Action _close;
    private readonly bool _referenceVoices;

    /// <param name="metric">A metric with a <see cref="MetricInfo.Take"/> value and a <see cref="MetricInfo.Compare"/>.</param>
    public MetricModalViewModel(MetricInfo metric, IReadOnlyList<Recording> recordings,
        IReadOnlyList<ReferenceVoice> references, int? activeId, Func<Recording, string?> takeAudio,
        Func<ReferenceVoice, string?> refAudio, PlaybackService playback, bool referenceVoices, Action close)
    {
        Metric = metric;
        var take = metric.Take ?? throw new ArgumentException($"{metric.Name} has no take value to compare.", nameof(metric));
        var compare = metric.Compare ?? throw new ArgumentException($"{metric.Name} has no comparison.", nameof(metric));
        _compare = compare;
        _referenceVoices = referenceVoices;
        _playback = playback;
        _close = close;
        _playback.PropertyChanged += OnPlaybackChanged;

        if (metric.Name == "perceived_weight")
        {
            var active = recordings.FirstOrDefault(r => r.Id == activeId) ?? recordings.FirstOrDefault();
            var source = WeightReading.Of(active).Source;
            if (WeightReading.Of(active).IsCommunity)
                _compare = compare = compare with { Blurb = $"{CommunityWeight.Caption}. {WeightScale.Guide}" };
            var matching = recordings.Where(r => WeightReading.Of(r).Source == source).ToArray();
            if (matching.Length != recordings.Count)
                _compare = compare with { Blurb = compare.Blurb + " Only takes from the same weight method are shown." };
            recordings = matching;
        }

        // Weight uses whole dB steps. Other comparisons retain their 6% padding.
        var values = recordings.Select(take)
            .Concat(compare.Gendered ? references.Select(compare.Reference) : [])
            .Where(v => v is { } x && double.IsFinite(x)).Select(v => v!.Value);
        var scale = ScaleFor(metric, values);
        (Lo, Hi) = scale;
        Bands = metric.Name == "perceived_weight" ? scale.WeightBands() : metric.Zones;
        double Pct(double v) => scale.Position(v) * 100;

        var takes = new List<ScaleTick>();
        foreach (var r in recordings)
        {
            if (take(r) is not { } v || !double.IsFinite(v)) continue;
            var audio = takeAudio(r);
            var text = metric.Name == "perceived_weight" ? Zones.Fmt(v) : Zones.Fmt(Math.Round(v * 10) / 10);
            takes.Add(new ScaleTick($"take-{r.Id}", v, Pct(v), r.DisplayId, TickKind.Take, r.Id == activeId, 0, audio,
                $"{r.DisplayId} — {r.Label}",
                $"{r.DisplayId} · {text}{metric.Unit}{(audio is not null ? " · 🔊 click to hear it" : "")}"));
        }
        Takes = AssignLanes(takes, 16);

        Refs = !compare.Gendered
            ? []
            : references.Select((rv, i) => (rv, i))
                .Where(x => compare.Reference(x.rv) is { } v && double.IsFinite(v))
                .Select(x =>
                {
                    var v = compare.Reference(x.rv)!.Value;
                    var audio = refAudio(x.rv);
                    return new ScaleTick($"ref-{x.i}", v, Pct(v), x.rv.Label, x.rv.IsFemale ? TickKind.Fem : TickKind.Masc,
                        false, 0, audio, x.rv.Label,
                        $"{x.rv.Label} · {Zones.Fmt(Math.Round(v))}{metric.Unit}{(audio is not null ? " · 🔊 click to hear it" : "")}");
                })
                .ToList();
    }

    internal static DisplayScale ScaleFor(MetricInfo metric, IEnumerable<double> values)
    {
        double lo = metric.Lo, hi = metric.Hi;
        foreach (var v in values)
        {
            lo = Math.Min(lo, v);
            hi = Math.Max(hi, v);
        }
        if (metric.Name == "perceived_weight") return DisplayScale.Weight.Include(lo).Include(hi);
        var pad = hi == lo ? 1 : (hi - lo) * 0.06;
        return new(lo - pad, hi + pad);
    }

    private readonly Comparison _compare;

    public MetricInfo Metric { get; }
    public string Heading => $"{Metric.Title} reference scale";
    public string Blurb => _compare.Blurb;
    public IReadOnlyList<Zone>? Bands { get; }
    public double Lo { get; }
    public double Hi { get; }
    public IReadOnlyList<ScaleTick> Takes { get; }
    public IReadOnlyList<ScaleTick> Refs { get; }
    public bool ShowRefs => _referenceVoices && _compare.Gendered;
    public bool HideRefs => _referenceVoices && !_compare.Gendered;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasSelection))]
    private ScaleTick? _selected;

    public bool HasSelection => Selected is not null;
    public string PlayerTitle => Selected is null ? "" : "🎧 " + Selected.PlayTitle;
    // Plain glyphs, not emoji: ⏸ renders as a colour-emoji box on Windows.
    public string PlayGlyph => Selected?.AudioPath is { } p && _playback.CurrentPath == p && _playback.IsPlaying ? "❚❚" : "▶";
    public double Progress => Selected?.AudioPath is { } p && _playback.CurrentPath == p ? _playback.Progress : 0;
    public string? SelectedKey => Selected?.Key;

    [RelayCommand]
    private void Tick(ScaleTick tick)
    {
        if (tick.AudioPath is null) return;
        if (Selected?.Key == tick.Key)
        {
            ClosePlayer(); // click the same one again → close the player
            return;
        }
        Selected = tick;
        _playback.Play(tick.AudioPath);
        OnPropertyChanged(nameof(PlayerTitle));
        OnPropertyChanged(nameof(SelectedKey));
    }

    [RelayCommand]
    private void PlayPause()
    {
        if (Selected?.AudioPath is { } p) _playback.Toggle(p);
    }

    [RelayCommand]
    private void Seek(double fraction)
    {
        if (Selected?.AudioPath is { } p) _playback.Seek(p, fraction);
    }

    [RelayCommand]
    private void ClosePlayer()
    {
        if (Selected?.AudioPath is { } p && _playback.CurrentPath == p) _playback.Stop();
        Selected = null;
        OnPropertyChanged(nameof(PlayerTitle));
        OnPropertyChanged(nameof(SelectedKey));
    }

    [RelayCommand]
    private void Close()
    {
        ClosePlayer();
        _close();
    }

    /// <summary>
    /// Greedy lanes: sort by position; each tick goes into the lowest lane whose
    /// last tick is at least <paramref name="minGapPct"/> to the left.
    /// </summary>
    internal static IReadOnlyList<ScaleTick> AssignLanes(List<ScaleTick> ticks, double minGapPct)
    {
        var laneRight = new List<double>();
        var result = new List<ScaleTick>(ticks.Count);
        foreach (var t in ticks.OrderBy(t => t.Pct))
        {
            var lane = laneRight.FindIndex(r => t.Pct - r >= minGapPct);
            if (lane == -1)
            {
                lane = laneRight.Count;
                laneRight.Add(t.Pct);
            }
            else laneRight[lane] = t.Pct;
            result.Add(t with { Lane = lane });
        }
        return result;
    }

    private void OnPlaybackChanged(object? sender, PropertyChangedEventArgs e)
    {
        OnPropertyChanged(nameof(PlayGlyph));
        OnPropertyChanged(nameof(Progress));
    }

    public void Dispose() => _playback.PropertyChanged -= OnPlaybackChanged;
}
