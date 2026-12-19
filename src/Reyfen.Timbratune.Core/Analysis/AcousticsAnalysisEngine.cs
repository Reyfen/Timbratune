using Reyfen.Timbratune.Acoustics;
using Reyfen.Timbratune.Core.Analysis.Ceilings;
using Reyfen.Timbratune.Core.Analysis.Tracks;
using Reyfen.Timbratune.Core.Diagnostics;
using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Core.Analysis;

/// <summary>
/// The analysis engine: measures a take with Reyfen.Timbratune.Acoustics (pure C#, no
/// external programs) following the measurement steps of analyze.py, then
/// hands the raw values to <see cref="AnalysisPostProcessor"/>. Every setting
/// below matches the corresponding analyze.py / parselmouth call.
/// </summary>
public sealed class AcousticsAnalysisEngine : IAnalysisEngine
{
    public const double PitchFloor = 75, PitchCeiling = 500;

    /// <summary>Frame spacings (s) that follow from the settings: pitch 0.75 / floor, intensity 0.8 / floor.</summary>
    public const double PitchStep = 0.75 / PitchFloor, IntensityStep = 0.8 / PitchFloor, HnrStep = 0.01;

    /// <summary>Burg formant analysis: formants per frame and window length (s); frames every window / 4.</summary>
    public const int FormantCount = 5;
    public const double FormantWindow = 0.025;

    private readonly IAnalysisScheduler _scheduler;
    public IWeightEstimator? WeightEstimator { get; init; }
    private WeightSession? History { get; init; }

    public IAnalysisEngine WithWeightHistory(WeightSession? history) => history == null ? this :
        new AcousticsAnalysisEngine(_scheduler)
        {
            LoudOutlierFraction = LoudOutlierFraction, FormantMethod = FormantMethod,
            WeightEstimator = WeightEstimator, History = history
        };

    public AcousticsAnalysisEngine() : this(null)
    {
    }

    /// <param name="scheduler">Where the analysis runs; default: the thread pool.</param>
    public AcousticsAnalysisEngine(IAnalysisScheduler? scheduler) => _scheduler = scheduler ?? NativeAnalysisScheduler.Default;

    /// <summary>The loudest share of frames ignored for the vowel-core loudness gate (see <see cref="RawAnalysisAssembler.LoudOutlierFraction"/>); 0 = analyze.py's gate.</summary>
    public double LoudOutlierFraction { get; init; } = RawAnalysisAssembler.LoudOutlierFraction;

    /// <summary>How the formant ceiling is chosen: the ceiling path, or analyze.py's 5500/5000 Hz (the parity tests, older takes).</summary>
    public FormantCeilingMethod FormantMethod { get; init; } = FormantCeilingMethod.Path;

    // The fixed-ceiling path only backfills legacy detail. Keep its original spectral scale.
    public IAnalysisEngine WithFormantMethod(FormantCeilingMethod method) => method == FormantMethod ? this
        : new AcousticsAnalysisEngine(_scheduler) { LoudOutlierFraction = LoudOutlierFraction, FormantMethod = method };

    public bool IsAvailable => true;
    public string? UnavailableReason => null;

    public Task<AnalysisResult> AnalyzeAsync(string wavPath, double registerFloorHz = AnalysisPostProcessor.DefaultRegisterFloorHz,
        CancellationToken cancellationToken = default, IProgress<double>? progress = null) =>
        RunAsync(() =>
        {
            using var stream = File.OpenRead(wavPath);
            return WavDecoder.Decode(stream);
        }, registerFloorHz, cancellationToken, progress);

    /// <summary>Analyzes a WAV read from <paramref name="wav"/> (no file needed, e.g. storage without paths).</summary>
    public Task<AnalysisResult> AnalyzeAsync(Stream wav, double registerFloorHz = AnalysisPostProcessor.DefaultRegisterFloorHz,
        CancellationToken cancellationToken = default, IProgress<double>? progress = null) =>
        RunAsync(() => WavDecoder.Decode(wav), registerFloorHz, cancellationToken, progress);

    /// <summary>Analyzes samples already in memory (e.g. decoded by a platform decoder).</summary>
    public Task<AnalysisResult> AnalyzeAsync(Sound sound, double registerFloorHz = AnalysisPostProcessor.DefaultRegisterFloorHz,
        CancellationToken cancellationToken = default, IProgress<double>? progress = null) =>
        RunAsync(() => sound, registerFloorHz, cancellationToken, progress);

    private async Task<AnalysisResult> RunAsync(Func<Sound> load, double floor, CancellationToken token, IProgress<double>? progress)
    {
        var (result, input) = await _scheduler.RunSavedAsync(() =>
        {
            var sound = load();
            var sink = WeightEstimator != null && progress != null ? new ScaledProgress(progress) : progress;
            var native = Analyze(sound, floor, token, sink);
            token.ThrowIfCancellationRequested();
            // The desktop mic is mono 44.1 kHz. Direct WAV imports may be stereo or at any rate.
            // Keep the original file and native measurements intact.
            Sound? modelInput = null;
            if (WeightEstimator != null)
            {
                var mono = sound.ChannelCount == 1 ? sound : new Sound(sound.ToMono(), sound.SamplingFrequency);
                modelInput = Acoustics.Formants.Resampler.Resample(mono, WeightSession.Rate);
                if (!ReferenceEquals(modelInput, sound))
                {
                    // After filtering or mixing, near-zero samples in pauses can look periodic to
                    // the model's pitch tracker. Match the PCM16 grid of a live take. The new
                    // mono/resampled buffer belongs to this pass, never to the caller.
                    var samples = modelInput.ToMono();
                    for (int i = 0; i < samples.Length; i++)
                        samples[i] = Math.Clamp(Math.Round(samples[i] * 32768), short.MinValue, short.MaxValue) / 32768;
                    modelInput = new Sound(samples, WeightSession.Rate);
                }
            }
            return (native, modelInput);
        }, token).ConfigureAwait(false);
        if (input == null) return result;
        result = await PerceivedWeight.CompleteAsync(WeightEstimator!, result, input, History, token, progress).ConfigureAwait(false);
        progress?.Report(1);
        return result;
    }

    private sealed class ScaledProgress(IProgress<double> progress) : IProgress<double>
    {
        public void Report(double value) => progress.Report(.68 * value);
    }

    private AnalysisResult Analyze(Sound sound, double registerFloorHz, CancellationToken cancellationToken, IProgress<double>? progress)
    {
        cancellationToken.ThrowIfCancellationRequested();
        // Stage weights: share of the analysis time measured on a 27.6 s take (Release).
        var stages = new StageProgress(progress is null ? null : progress.Report, 93.5, 2, 1, 2.5);
        TrackView tracks;
        using (Timing.Measure("analysis.measure")) tracks = MeasureTracks(sound, LoudOutlierFraction, stages.Stage(0), FormantMethod);
        RawAnalysis raw;
        using (Timing.Measure("analysis.assemble")) raw = RawAnalysisAssembler.Assemble(tracks);
        stages.Complete(1);
        AnalysisResult result;
        using (Timing.Measure("analysis.postprocess")) result = AnalysisPostProcessor.Process(raw, registerFloorHz);
        stages.Complete(2);
        TakeSeries series;
        using (Timing.Measure("analysis.series")) series = FrameSeriesBuilder.ForTake(tracks);
        stages.Complete(3);
        return result with { Series = series };
    }

    /// <summary>All raw measurements of one sound (independent analyses run in parallel).</summary>
    public static RawAnalysis Measure(Sound sound, Action<double>? progress = null, FormantCeilingMethod formantMethod = FormantCeilingMethod.Path)
    {
        var stages = new StageProgress(progress, 0.97, 0.03);
        var tracks = MeasureTracks(sound, RawAnalysisAssembler.LoudOutlierFraction, stages.Stage(0), formantMethod);
        RawAnalysis raw;
        using (Timing.Measure("analysis.assemble")) raw = RawAnalysisAssembler.Assemble(tracks);
        stages.Complete(1);
        return raw;
    }

    /// <summary>The frame-level tracks of the whole sound (all tracks, the default loud-vowel gate).</summary>
    /// <param name="progress">Called with the fraction done (0–1), from any thread.</param>
    public static TrackView MeasureTracks(Sound sound, Action<double>? progress = null) =>
        MeasureTracks(sound, RawAnalysisAssembler.LoudOutlierFraction, progress);

    /// <summary>The same with another loud-vowel gate (0 = analyze.py's).</summary>
    public static TrackView MeasureTracks(Sound sound, double loudOutlierFraction, Action<double>? progress = null,
        FormantCeilingMethod formantMethod = FormantCeilingMethod.Path, CeilingScoring? ceilingScoring = null) =>
        SavedTrackProvider.Measure(sound, TrackSet.All, loudOutlierFraction, progress, formantMethod, ceilingScoring);
}
