using Reyfen.Timbratune.Acoustics;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Core.Analysis;

/// <summary>Optional local scorer. Its two-second input and its whole-file input have the same scale.</summary>
public interface IWeightEstimator
{
    Task<WeightReading> EstimateAsync(double[] mono44100, CancellationToken token);
}

public readonly record struct WeightReading(double? Score, double? PitchHz, double VoiceAge = 0, bool Unavailable = false);

/// <summary>One session per take. Only the analysis thread touches this object's state.</summary>
public sealed class WeightSession(IWeightEstimator estimator)
{
    internal const int Rate = 44100, Window = 2 * Rate, Step = Rate / 5;
    private readonly List<TimedValue> _points = [];
    private Task<WeightReading>? _pending;
    private int _end;
    private WeightReading _last;
    private double _lastTime;
    public IReadOnlyList<TimedValue> Points => _points;
    public double? MedianPitch { get; private set; }
    public bool Unavailable => _last.Unavailable;

    internal void Update(Sound sound, bool final, AnalysisResult? result, List<TimedValue> line)
    {
        if (_pending?.IsCompleted == true)
        {
            _last = _pending.IsCompletedSuccessfully ? _pending.Result : new(null, null, Unavailable: true);
            _pending = null;
            _lastTime = (double)_end / Rate;
            if (_points.Count > 0 && _lastTime - _points[^1].T > .42)
                _points.Add(new(_points[^1].T + .2, double.NaN));
            _points.Add(new(_lastTime, _last.VoiceAge <= .55 ? _last.Score ?? double.NaN : double.NaN));
        }

        // At most one request in flight. Snapshot only immutable PCM from the live signal.
        if (!final && !Unavailable && _pending == null && sound.SampleCount >= Math.Max(Window, _end + Step))
        {
            _end = sound.SampleCount / Step * Step;
            var wave = sound.Channel(0).Slice(_end - Window, Window).ToArray();
            _pending = Task.Run(() => estimator.EstimateAsync(wave, CancellationToken.None));
        }
        line.Clear();
        line.AddRange(_points);
        bool show = sound.Duration - _lastTime <= .65 && _last.VoiceAge <= .55 && _last.Score.HasValue;
        MedianPitch = show ? _last.PitchHz : null;
        if (result == null) return;
        var weight = result.Metrics.Weight ??= new();
        weight.Estimator = PerceivedWeight.Model;
        weight.Score = show ? Math.Round(_last.Score!.Value, 2) : null;
        weight.Status = Unavailable ? "unavailable" : show ? "live" : sound.Duration < 2 ? "short" : "quiet";
        result.Metrics.Pitch.VoicedMedianHz = MedianPitch is { } hz ? Math.Round(hz, 1) : null;
        PerceivedWeight.Trends(result, _points);
    }
}

internal static class PerceivedWeight
{
    internal const string Model = "0.4.9-adjusted";

    internal static async Task<AnalysisResult> CompleteAsync(IWeightEstimator estimator, AnalysisResult result,
        Sound sound, WeightSession? history, CancellationToken token, IProgress<double>? progress)
    {
        var w = result.Metrics.Weight ??= new();
        w.Estimator = Model;
        if (sound.SampleCount < WeightSession.Window)
        {
            w.Status = "short";
            return result;
        }

        // Bound memory for long imports. A normal take has one independent whole-file score.
        const int max = 180 * WeightSession.Rate;
        int parts = (sound.SampleCount - 1) / max + 1;
        double scores = 0, pitches = 0;
        int measured = 0;
        for (int i = 0; i < parts; i++)
        {
            int from = (int)((long)i * sound.SampleCount / parts);
            int to = (int)((long)(i + 1) * sound.SampleCount / parts);
            var part = await estimator.EstimateAsync(sound.Channel(0).Slice(from, to - from).ToArray(), token).ConfigureAwait(false);
            if (part.Unavailable)
            {
                w.Status = "unavailable";
                return result;
            }
            if (part.Score is double value && part.PitchHz is double pitch)
            {
                scores += value;
                pitches += pitch;
                measured++;
            }
            progress?.Report(.68 + .18 * (i + 1) / parts);
        }
        if (measured == 0) w.Status = "quiet";
        else
        {
            w.Score = Math.Round(scores / measured, 2);
            if (parts > 1) w.Status = "sections";
            else result.Metrics.Pitch.VoicedMedianHz = Math.Round(pitches, 1);
        }

        var windows = new List<TimedValue>();
        if (history != null)
            windows.AddRange(history.Points.Where(p => p.T <= sound.Duration));
        // Imports have no live graph. Sample one real window per trend slice, also covering
        // short recordings that ended before the first live estimate arrived.
        bool useHistory = windows.Any(p => double.IsFinite(p.Value));
        if (!useHistory && measured > 0 && result.Detail.Trends is { } trends)
        {
            windows.Clear();
            int previous = -1;
            foreach (var slice in trends.Points)
            {
                int end = Math.Clamp((int)Math.Round((slice.T + 1) * WeightSession.Rate), WeightSession.Window, sound.SampleCount);
                if (end == previous) continue;
                previous = end;
                var samples = sound.Channel(0).Slice(end - WeightSession.Window, WeightSession.Window).ToArray();
                var point = await estimator.EstimateAsync(samples, token).ConfigureAwait(false);
                if (point.Unavailable) break;
                windows.Add(new((double)end / WeightSession.Rate, point.VoiceAge <= .55 ? point.Score ?? double.NaN : double.NaN));
                progress?.Report(.86 + .13 * windows.Count / trends.Points.Count);
            }
        }
        Trends(result, windows);
        if (result.Series != null && windows.Count > 0)
        {
            result.Series.Version = TakeSeries.WithPerceivedWeight;
            var trace = FrameSeriesBuilder.Series(windows, "/ 7",
                useHistory ? .2 : null, 2, "0.4.9 adjusted · preceding two seconds, time at window end");
            result.Series.Series[WeightModule.Perceived.Name] = trace;
            if (useHistory) result.Detail.WeightWindows = trace;
        }
        return result;
    }

    internal static void Trends(AnalysisResult result, IReadOnlyList<TimedValue> windows)
    {
        if (result.Detail.Trends == null) return;
        var id = MetricRegistry.Default.Id(WeightModule.Perceived);
        int cursor = 0;
        foreach (var slice in result.Detail.Trends.Points)
        {
            // Use each window's midpoint, so short slices see the speech the model heard.
            double sum = 0;
            int n = 0;
            while (cursor < windows.Count && windows[cursor].T - 1 < slice.End)
            {
                var point = windows[cursor++];
                if (double.IsFinite(point.Value) && point.T - 1 >= slice.Start)
                {
                    sum += point.Value;
                    n++;
                }
            }
            slice.Values[id.Index] = n == 0 ? null : Math.Round(sum / n, 2);
        }
    }
}
