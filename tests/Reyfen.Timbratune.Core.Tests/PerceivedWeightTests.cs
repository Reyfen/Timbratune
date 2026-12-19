using Reyfen.Timbratune.Acoustics;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Metrics;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;
using Reyfen.Timbratune.Core.Json;
using Reyfen.Timbratune.Core.Models;
using Reyfen.Timbratune.Core.Storage;

namespace Reyfen.Timbratune.Core.Tests;

public sealed class PerceivedWeightTests
{
    private const int Rate = 44100;
    private static readonly string Clip = Path.Combine(AppContext.BaseDirectory, "Fixtures", "vctk_f294.wav");

    private sealed class Estimator(Func<double[], Task<WeightReading>> read) : IWeightEstimator
    {
        public int Calls;
        public Task<WeightReading> EstimateAsync(double[] samples, CancellationToken token)
        {
            Interlocked.Increment(ref Calls);
            return read(samples);
        }
    }

    [Fact]
    public async Task Whole_file_and_windows_are_independent_and_survive_serialization()
    {
        var estimator = new Estimator(w => Task.FromResult(new WeightReading(w.Length == 2 * Rate ? 4.12 : 3.21, 198)));
        var engine = new AcousticsAnalysisEngine { WeightEstimator = estimator };
        var result = await engine.AnalyzeAsync(Clip);
        var take = Assert.Single(TimbratuneJson.ReadRecordings(TimbratuneJson.WriteRecordings([result.Metrics])));
        Assert.Equal(3.21, take.Weight!.Score);
        Assert.Equal("0.4.9-adjusted", take.Weight.Estimator);
        Assert.NotNull(take.Weight.H1a3cDb);
        Assert.Equal(198d, take.Pitch.VoicedMedianHz);
        Assert.NotNull(take.Formants.VtlCm);
        var detail = TimbratuneJson.ReadDetail(TimbratuneJson.WriteDetail(result.Detail))!;
        var index = MetricRegistry.Default.Id(WeightModule.Perceived).Index;
        Assert.Contains(detail.Trends!.Points, p => p.Values[index] == 4.12);
        using var buffer = new MemoryStream();
        TimbratuneJson.WriteSeries(buffer, result.Series!);
        buffer.Position = 0;
        var series = TimbratuneJson.ReadSeries(buffer)!;
        Assert.Equal(TakeSeries.WithPerceivedWeight, series.Version);
        Assert.Contains(TakeSeries.Weight, series.Series.Keys);
        Assert.Contains(4.12, series.Series[WeightModule.Perceived.Name].Values);
    }

    [Fact]
    public async Task Archive_retains_live_trace_and_independent_saved_reading()
    {
        var estimator = new Estimator(w => Task.FromResult(new WeightReading(w.Length == 2 * Rate ? 3.17 : 4.93, 185)));
        using var stream = File.OpenRead(Clip);
        var live = new LiveAnalyzer(weightEstimator: estimator);
        live.Append(WavDecoder.Decode(stream).Channel(0)[..(2 * Rate)]);
        live.Update();
        for (int i = 0; i < 100 && live.WeightHistory!.Points.Count == 0; i++)
        {
            await Task.Delay(10);
            live.Update(full: false);
        }
        Assert.Equal(3.17, Assert.Single(live.WeightHistory!.Points).Value);
        var engine = new AcousticsAnalysisEngine { WeightEstimator = estimator }.WithWeightHistory(live.WeightHistory);
        var result = await engine.AnalyzeAsync(Clip);
        using var output = new MemoryStream();
        TakeArchive.Write(output, result.Metrics, result.Detail, result.Series!, Clip);
        output.Position = 0;
        var saved = TakeArchive.Read(output);
        Assert.Equal(4.93, saved.Metrics.Weight!.Score);
        Assert.Equal(3.17, Assert.Single(saved.Detail!.WeightWindows!.Values));
        Assert.Equal(3.17, Assert.Single(saved.Series!.Series[WeightModule.Perceived.Name].Values));
        Assert.Equal(2, estimator.Calls);
    }

    [Fact]
    public async Task Stereo_import_only_converts_the_model_input()
    {
        const int rate = 48000;
        var samples = Enumerable.Range(0, 3 * rate).Select(i => Math.Sin(i * 2 * Math.PI * 200 / rate) * .5).ToArray();
        var sound = new Sound([samples, new double[samples.Length]], rate);
        double[]? first = null;
        var estimator = new Estimator(w =>
        {
            first ??= w;
            return Task.FromResult(new WeightReading(4.5, 200));
        });
        var result = await new AcousticsAnalysisEngine { WeightEstimator = estimator }.AnalyzeAsync(sound);
        Assert.Equal(4.5, result.Metrics.Weight!.Score);
        Assert.Equal(3 * Rate, first!.Length);
        Assert.InRange(first[Rate..(2 * Rate)].Max(), .249, .251);
        Assert.True(first.All(v => v * 32768 == Math.Round(v * 32768)));
        Assert.InRange(sound.Channel(0)[60], .4999, .5001);
        Assert.Equal(2, sound.ChannelCount);
        Assert.Equal(3 * rate, sound.SampleCount);
    }

    [Theory]
    [InlineData(true, "unavailable")]
    [InlineData(false, "quiet")]
    public async Task Missing_model_or_speech_does_not_invent_weight_or_lose_the_native_analysis(bool unavailable, string status)
    {
        var estimator = new Estimator(_ => Task.FromResult(new WeightReading(null, null, Unavailable: unavailable)));
        var engine = new AcousticsAnalysisEngine { WeightEstimator = estimator };
        var result = await engine.AnalyzeAsync(Clip);
        Assert.Equal(status, result.Metrics.Weight!.Status);
        Assert.Null(result.Metrics.Weight.Score);
        Assert.Null(result.Metrics.Pitch.VoicedMedianHz);
        Assert.NotNull(result.Metrics.Pitch.MeanHz);
        Assert.NotNull(result.Metrics.Weight.H1a3cDb);
        Assert.DoesNotContain(WeightModule.Perceived.Name, result.Series!.Series.Keys);
        Assert.Equal(1, estimator.Calls);
    }

    [Fact]
    public async Task Under_two_seconds_never_calls_the_scorer()
    {
        var estimator = new Estimator(_ => throw new InvalidOperationException());
        using var stream = File.OpenRead(Clip);
        var samples = WavDecoder.Decode(stream).Channel(0)[..Rate].ToArray();
        var result = await new AcousticsAnalysisEngine { WeightEstimator = estimator }.AnalyzeAsync(new Sound(samples, Rate));
        Assert.Equal("short", result.Metrics.Weight!.Status);
        Assert.Null(result.Metrics.Weight.Score);
        Assert.Equal(0, estimator.Calls);
    }

    [Fact]
    public async Task Live_analysis_skips_backlog_and_hides_an_outdated_value()
    {
        var entered = new TaskCompletionSource<int>(TaskCreationOptions.RunContinuationsAsynchronously);
        var reply = new TaskCompletionSource<WeightReading>(TaskCreationOptions.RunContinuationsAsynchronously);
        var estimator = new Estimator(w => { entered.TrySetResult(w.Length); return reply.Task; });
        using var stream = File.OpenRead(Clip);
        var samples = WavDecoder.Decode(stream).Channel(0).ToArray();
        var live = new LiveAnalyzer(weightEstimator: estimator);
        live.Append(samples.AsSpan(0, Rate * 2));
        live.Update();
        Assert.Equal(Rate * 2, await entered.Task.WaitAsync(TimeSpan.FromSeconds(5)));
        for (int i = 0; i < 4; i++)
        {
            live.Append(samples.AsSpan(i * Rate / 5, Rate / 5));
            var frame = live.Update(full: false);
            Assert.NotNull(frame.Contour);
            Assert.InRange(frame.PeakDbfs, -60d, 0d);
        }
        Assert.Equal(1, estimator.Calls);
        reply.SetResult(new WeightReading(3.4, 192));
        for (int i = 0; i < 50 && live.WeightHistory!.Points.Count == 0; i++)
        {
            await Task.Delay(5);
            var frame = live.Update();
            Assert.Null(frame.WindowPitchHz);
            Assert.Null(frame.Result!.Metrics.Weight!.Score);
        }
        Assert.Equal(3.4, live.WeightHistory!.Points[0].Value);
    }
}
