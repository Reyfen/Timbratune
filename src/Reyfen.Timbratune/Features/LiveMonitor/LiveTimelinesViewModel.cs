using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Domain;
using CommunityToolkit.Mvvm.ComponentModel;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Shared;

namespace Reyfen.Timbratune.Features.LiveMonitor;

/// <summary>A metric with a live timeline, and its id in the registry that measures it.</summary>
public sealed record LiveLine(MetricId Id, MetricInfo Info)
{
    public LiveTimeline Timeline => Info.Live!;

    /// <summary>Select one weight scale and place the training cues first without changing registry IDs.</summary>
    public static IReadOnlyList<LiveLine> ForDisplay(MetricRegistry registry, bool perceivedWeight, bool size) =>
        From(registry).Where(l => size || l.Info.Name != "size")
            .Where(l => l.Info.Name != (perceivedWeight ? "weight" : "perceived_weight"))
            .OrderBy(l => MetricOrder.Priority(l.Info.Name)).ToList();

    /// <summary>The registry's metrics with a live timeline, in registry order.</summary>
    public static IReadOnlyList<LiveLine> From(MetricRegistry registry) =>
        registry.Metrics.Where(m => m.Info.Live is not null).Select(m => new LiveLine(m.Id, m.Info)).ToList();
}

/// <summary>
/// One live metric chart: fixed title and zones, plus the smoothed line, its current
/// value and the visible time range, which update in place so the chart (and its easing)
/// survives each refresh.
/// </summary>
public sealed partial class TimelineViewModel(LiveLine line) : ObservableObject
{
    public bool IsWeight { get; } = line.Info.Name == "perceived_weight";
    public string Title { get; } = line.Info.Title;
    public bool IsSize { get; } = line.Info.Name == "size";
    public string Description { get; } = line.Timeline.Caption;
    [ObservableProperty] private string _caption = line.Timeline.Caption;
    public string Unit { get; } = line.Info.Unit;
    /// <summary>Keep showing the last value however old it is (loudness: always measured, silence included).</summary>
    public bool HoldValue { get; } = line.Timeline.HoldValue;
    public IReadOnlyList<Zone> Zones { get; } = line.Info.Zones ?? [];
    [ObservableProperty, NotifyPropertyChangedFor(nameof(Lo), nameof(Hi))]
    private DisplayScale _scale = new(line.Info.Lo, line.Info.Hi);
    public double Lo => Scale.Lo;
    public double Hi => Scale.Hi;

    // This view model lives for one recording, including changes to the time window.
    internal void IncludeWeight(IReadOnlyList<TimedValue> points)
    {
        var scale = Scale;
        for (int i = 0; i < points.Count; i++) scale = scale.Include(points[i].Value);
        Scale = scale;
    }

    [ObservableProperty] private IReadOnlyList<TimedValue> _line = [];
    /// <summary>The current point's value (the dot), e.g. "182 Hz"; empty before there is one, or once it is stale.</summary>
    [ObservableProperty] private string _valueText = "";
    /// <summary>Color of the current label, with the live margin for weight. Null when there is no value.</summary>
    [ObservableProperty] private ZoneColorKey? _valueZone;
    [ObservableProperty] private SpeechAxis? _speechAxis;
    [ObservableProperty] private double _axisStart;
    [ObservableProperty] private double _axisDuration = 10;
}

/// <summary>A choice for how much of the take the live graphs show.</summary>
public sealed record LiveWindowOption(string Label, double? Seconds)
{
    public static IReadOnlyList<LiveWindowOption> All { get; } =
    [
        new("whole take", null),
        new("last 10 s", 10),
        new("last 30 s", 30),
        new("last 60 s", 60),
        new("last 120 s", 120),
    ];

    public override string ToString() => Label;
}

/// <summary>
/// The live timelines shown while recording. With the whole take shown, the time axis
/// grows with speech and shortens long pauses. With a fixed window the axis slides so it
/// always shows the last N seconds at a constant scale.
/// Each line is smoothed over a window centred on its time: the newest part is a quick
/// estimate from the past only, and it is corrected in place as the next audio arrives.
/// The unsettled tail leans on a damped trend prediction, which also carries the line to
/// "now" so the current point is always shown (see <see cref="SmoothingSpec"/>). The timelines
/// are the registry's metrics with a <see cref="MetricInfo.Live"/> timeline, each with its own
/// smoothing (<see cref="LiveLine"/>), so a chart and its line can't get out of step.
/// One instance lives for the whole recording; <see cref="Compute"/> does the work off the
/// UI thread and <see cref="Apply"/> updates the charts in place.
/// </summary>
public sealed partial class LiveTimelinesViewModel : ObservableObject
{
    // Pitch keeps its intonation: a short median (about 0.2 s) removes single-frame octave
    // slips and softens path revisions; voiced bits from 30 ms are kept. The median never
    // reaches across an unvoiced gap over 60 ms (it would flip from one side's pitch to the
    // other's mid-gap), but within a phrase gaps up to 0.5 s are drawn as a straight line:
    // the tracker loses the voice on consonants and in fast pitch jumps (e.g. 0.25–0.3 s in
    // the middle of an upspeak rise), which used to split one phrase into pieces. Jumps no
    // voice makes in 20 ms still break the line (octave slips flip the median between
    // octaves). Like loudness, intonation turns too quickly for a trend: measured, holding
    // the newest value moved the dot less and stayed closer to the saved contour than predicting.
    public static readonly SmoothingSpec PitchSmoothing = new(WindowStatistic.Median, 0.1, 3, 0.06, Step: 0.02)
        { PolishRadius = 1, TrendDamping = 0, MaxStepRatio = Math.Pow(2, 3.0 / 12), BridgeGap = ContourBridgeGap }; // > 3 st in 20 ms = a slip

    /// <summary>Longest unvoiced gap inside a phrase that the pitch contours (live and saved) join with a straight line.</summary>
    public const double ContourBridgeGap = Core.Analysis.Metrics.Pitch.PitchModule.ContourBridgeGap;

    /// <summary>What one refresh shows: the visible range, the pitch detail and every line (in <see cref="Timelines"/> order).</summary>
    public sealed record Frame(double Elapsed, double AxisStart, double AxisDuration, RecordingDetail? Detail,
        IReadOnlyList<TimedValue> PitchLine, IReadOnlyList<TimedValue>[] Lines)
    {
        public double? WindowPitchHz { get; init; }
        public double PeakDbfs { get; init; }
        public SpeechAxis? Scale { get; init; }
        public bool WeightUnavailable { get; init; }
        public bool IsCommunity { get; init; }
    }

    /// <param name="lines">The timelines (<see cref="LiveLine.From"/>), as given to <see cref="Compute"/>.</param>
    public LiveTimelinesViewModel(IReadOnlyList<LiveLine> lines)
    {
        Timelines = lines.Select(l => new TimelineViewModel(l)).ToList();
        // Keep the frame-indexed array intact. The pitch contour has its own control.
        BeforePitch = Timelines.Where((_, i) => MetricOrder.Priority(lines[i].Info.Name) < MetricOrder.Pitch).ToList();
        AfterPitch = Timelines.Where((_, i) => MetricOrder.Priority(lines[i].Info.Name) > MetricOrder.Pitch).ToList();
        SizeChart = Chart("size");
        WeightChart = Chart("perceived_weight") ?? Chart("weight");
        VariabilityChart = Chart("pitch_sd");
        OtherCharts = AfterPitch.Where(t => t != VariabilityChart).ToList();

        TimelineViewModel? Chart(string name) =>
            Timelines.Where((_, i) => lines[i].Info.Name == name).FirstOrDefault();
    }

    [ObservableProperty] private double _elapsed;
    [ObservableProperty] private SpeechAxis? _speechAxis;
    [ObservableProperty] private double _axisStart;
    [ObservableProperty] private double _axisDuration = 10;
    [ObservableProperty] private RecordingDetail? _detail;
    [ObservableProperty] private IReadOnlyList<TimedValue> _pitchLine = [];
    /// <summary>The live pitch now (the contour's dot), e.g. "182 Hz"; empty when there is none or it is stale.</summary>
    [ObservableProperty] private string _pitchText = "";
    [ObservableProperty] private double _inputLevel = -60;
    [ObservableProperty] private string _inputText = "";
    [ObservableProperty] private string _timeHint = "The dot shows your latest reading.";
    [ObservableProperty] private string _windowPitch = "";
    [ObservableProperty] private ZoneColorKey? _pitchZone;

    public IReadOnlyList<Zone> PitchZones => Core.Analysis.Metrics.Pitch.PitchModule.Mean.Zones!;
    public IReadOnlyList<TimelineViewModel> Timelines { get; }
    public IReadOnlyList<TimelineViewModel> BeforePitch { get; }
    public IReadOnlyList<TimelineViewModel> AfterPitch { get; }
    public TimelineViewModel? SizeChart { get; }
    public TimelineViewModel? WeightChart { get; }
    public TimelineViewModel? VariabilityChart { get; }
    public IReadOnlyList<TimelineViewModel> OtherCharts { get; }

    /// <summary>Leave room for the first two-second score, then show at most one second of empty space.</summary>
    public static double AxisFor(double elapsed) => Math.Max(4, Math.Ceiling(elapsed - 1e-9));

    /// <summary>Everything a refresh needs, computed from a snapshot (safe on any thread).</summary>
    /// <param name="lines">The timelines, from the registry that made the snapshot's series.</param>
    public static Frame Compute(LiveSnapshot snapshot, IReadOnlyList<LiveLine> lines, double? window = null)
    {
        double start, duration;
        if (window is { } w)
        {
            duration = w;
            start = Math.Max(w, snapshot.Elapsed) - w;
        }
        else
        {
            start = 0;
            duration = AxisFor(snapshot.Elapsed);
        }
        var detail = snapshot.Contour ?? snapshot.Result?.Detail;
        var now = snapshot.Elapsed;
        List<TimedValue> Smooth(IReadOnlyList<TimedValue> points, SmoothingSpec spec) =>
            RecentWindow.Smooth(RecentWindow.From(points, start - spec.HalfWidth - spec.MaxGap), spec, start, now);

        var s = snapshot.Series;
        var pitch = Voiced(detail);
        var scale = window is null ? SpeechAxis.ForTake(pitch, now) : null;
        var floor = detail?.RegisterFloorHz ?? AnalysisPostProcessor.DefaultRegisterFloorHz;
        var phraseEnds = detail?.Phrases.Select(p => p.End).ToList();
        var pitchLine = RecentWindow.Smooth(RecentWindow.From(pitch, start - PitchSmoothing.HalfWidth - ContourBridgeGap),
            PitchSmoothing, start, now, phraseEnds);
        var inputs = new LiveLineInputs(detail, pitch, floor);
        var smoothed = new IReadOnlyList<TimedValue>[lines.Count];
        for (var i = 0; i < smoothed.Length; i++)
        {
            var timeline = lines[i].Timeline;
            // The score is already computed over a window. Extra smoothing would delay the feedback.
            smoothed[i] = lines[i].Info.Name switch
            {
                // The community source has one raw value per voiced frame, so it needs the smoothing.
                "perceived_weight" when snapshot.WeightReading.IsCommunity =>
                    WeightPoints(Smooth(s[snapshot.WeightReading.Source], timeline.Smoothing), snapshot.WeightReading),
                "perceived_weight" => WeightPoints(RecentWindow.From(s[snapshot.WeightReading.Source], start), snapshot.WeightReading),
                "pitch_sd" => RecentWindow.From(SpeechStatistics.Movement(pitch), start),
                // The private 0.5.0 engine sends size every 200 ms, already averaged over 1.5 s. The community
                // engine sends one raw value per vowel frame.
                "size" when !snapshot.WeightReading.IsCommunity => RecentWindow.From(s[lines[i].Id], start),
                "size" => RecentWindow.Smooth(s[lines[i].Id], timeline.Smoothing, start, now,
                    splitAt: RecentWindow.SizeBreaks(pitch, s[lines[i].Id])),
                _ => Smooth(timeline.Points?.Invoke(inputs) ?? s[lines[i].Id], timeline.Smoothing)
            };
        }
        return new Frame(now, start, duration, detail, pitchLine, smoothed)
            { Scale = scale, PeakDbfs = snapshot.PeakDbfs, WindowPitchHz = snapshot.WindowPitchHz, WeightUnavailable = snapshot.WeightUnavailable, IsCommunity = snapshot.WeightReading.IsCommunity };
    }

    // Convert the local segment once, before history joins, Read meters and chart rendering.
    // Preserve time and gaps, including NaNs where the live model has no voice sample.
    private static TimedValue[] WeightPoints(IReadOnlyList<TimedValue> source, WeightReading weight)
    {
        var result = new TimedValue[source.Count];
        for (int i = 0; i < source.Count; i++)
            result[i] = new(source[i].T, weight.Estimate(source[i].Value) ?? double.NaN);
        return result;
    }

    /// <summary>Shows a computed frame (UI thread).</summary>
    public void Apply(Frame frame, Zone? weightLabel = null)
    {
        Elapsed = frame.Elapsed;
        AxisStart = frame.AxisStart;
        AxisDuration = frame.AxisDuration;
        SpeechAxis = frame.Scale;
        TimeHint = SpeechAxis == null ? "The dot shows your latest reading." : "Double slashes mark shortened pauses.";
        Detail = frame.Detail;
        PitchLine = frame.PitchLine;
        InputLevel = frame.PeakDbfs;
        InputText = InputLevel >= -.1 ? "Peak at limit" : InputLevel <= -60 ? "Quiet" : $"{InputLevel:0} dBFS";
        WindowPitch = frame.WindowPitchHz is { } hz ? $"Recent median  {hz:0} Hz" : "";
        (PitchText, PitchZone) = CurrentValue(frame.PitchLine, "Hz", PitchZones, frame.Elapsed, hold: false);
        for (var i = 0; i < Timelines.Count; i++)
        {
            var t = Timelines[i];
            t.SpeechAxis = frame.Scale;
            t.AxisStart = frame.AxisStart;
            t.AxisDuration = frame.AxisDuration;
            if (t.IsWeight) t.IncludeWeight(frame.Lines[i]);
            t.Line = frame.Lines[i];
            if (t.IsSize || t.IsWeight)
            {
                int end = t.Line.Count - 1;
                while (end >= 0 && !double.IsFinite(t.Line[end].Value)) end--;
                bool missing = end < 0 || frame.Elapsed - t.Line[end].T > LiveWeightLabel.FreshSeconds;
                bool failed = t.IsWeight && frame.WeightUnavailable;
                if (missing || failed || (t.IsWeight && end < t.Line.Count - 1))
                {
                    t.ValueZone = null;
                    t.ValueText = failed ? "Unavailable" : "—";
                    t.Caption = failed ? "Weight analysis unavailable" :
                        end < 0 ? (t.IsSize ? "Waiting for a clear vowel" : "Listening for voiced speech") :
                        $"Last reading at {t.Line[end].T:0.0} s · {t.Line[end].Value:0.00} {t.Unit}";
                    continue;
                }
                t.Caption = t.IsWeight && frame.IsCommunity ? CommunityWeight.Caption : t.Description;
            }
            var (text, color) = CurrentValue(t.Line, t.Unit, t.Zones, frame.Elapsed, t.HoldValue, t.IsWeight);
            t.ValueText = text;
            t.ValueZone = t.IsWeight ? weightLabel?.Color ?? color : color;
        }
    }

    /// <summary>A live value disappears this long after its metric was last measured (e.g. you stopped talking).</summary>
    public const double StaleAfterSeconds = 5;

    /// <summary>At or below this a dB value is the analysis' "no signal" marker, not a level.</summary>
    private const double NoSignalDb = -100;

    /// <summary>
    /// The line's newest value — where the chart puts its dot — with as many decimals as
    /// the unit needs to move visibly ("182 Hz", "64.3 dB", "2.4 st", "0.81 %"), and the
    /// zone it sits in (beyond the outer zones counts as those, as the chart's bands do).
    /// Empty before the first value, and <see cref="StaleAfterSeconds"/> after the last one
    /// unless <paramref name="hold"/>.
    /// </summary>
    public static (string Text, ZoneColorKey? Zone) CurrentValue(IReadOnlyList<TimedValue> line, string unit,
        IReadOnlyList<Zone> zones, double now, bool hold, bool isWeight = false)
    {
        for (var i = line.Count - 1; i >= 0; i--)
        {
            var (t, v) = (line[i].T, line[i].Value);
            if (double.IsNaN(v)) continue;
            if (!hold && now - t > StaleAfterSeconds) break;
            // The analysis writes −300 dB for a frame with no signal at all (digital silence): nothing to show.
            if (!isWeight && unit == "dB" && v <= NoSignalDb) break;
            var format = isWeight ? "0.00" : unit switch { "Hz" => "0", "%" => "0.00", _ => "0.0" };
            return ($"{v.ToString(format, System.Globalization.CultureInfo.InvariantCulture)} {unit}".TrimEnd(), ZoneAt(zones, v));
        }
        return ("", null);
    }

    /// <summary>The zone holding <paramref name="v"/>; below the first zone counts as the first, above the last as the last.</summary>
    private static ZoneColorKey? ZoneAt(IReadOnlyList<Zone> zones, double v)
    {
        if (zones.Count == 0) return null;
        if (v < zones[0].From) return zones[0].Color;
        foreach (var z in zones)
            if (v < z.To) return z.Color;
        return zones[^1].Color;
    }

    private static List<TimedValue> Voiced(RecordingDetail? detail)
    {
        var result = new List<TimedValue>();
        if (detail is null) return result;
        for (var i = 0; i < detail.Frames.T.Count && i < detail.Frames.Hz.Count; i++)
            if (detail.Frames.Hz[i] is { } hz) result.Add(new TimedValue(detail.Frames.T[i], hz));
        return result;
    }
}
