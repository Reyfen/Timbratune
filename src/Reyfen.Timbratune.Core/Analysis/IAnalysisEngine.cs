namespace Reyfen.Timbratune.Core.Analysis;

/// <summary>
/// Turns a WAV file into metrics + register detail. The community app uses
/// <see cref="AcousticsAnalysisEngine"/> (pure C#, every platform); the test
/// suite also has a Praat-backed engine used as a reference.
/// </summary>
public interface IAnalysisEngine
{
    /// <summary>Called once when the app resolves the engine. Offline in both implementations.</summary>
    bool Initialize(Diagnostics.IAppLog log) => IsAvailable;
    bool HasPerceivedWeight => false;
    bool HasSizeTrack => HasPerceivedWeight;
    ILiveAnalysis StartLive(int rate) => new CommunitySession(rate);
    IAnalysisEngine WithRecording(ILiveAnalysis? live) => this;

    /// <summary>True when the engine can run.</summary>
    bool IsAvailable { get; }

    /// <summary>Human-readable reason when <see cref="IsAvailable"/> is false.</summary>
    string? UnavailableReason { get; }

    /// <summary>
    /// This engine measuring formants with <paramref name="method"/>: a take re-analysed for a
    /// missing part (e.g. the trend backfill) must keep the method its numbers were made with.
    /// Engines with one method (the Praat reference: Legacy) return themselves.
    /// </summary>
    IAnalysisEngine WithFormantMethod(Ceilings.FormantCeilingMethod method) => this;

    /// <param name="progress">Receives the fraction done (0–1) while the analysis runs, when the engine can tell.</param>
    Task<AnalysisResult> AnalyzeAsync(string wavPath, double registerFloorHz = AnalysisPostProcessor.DefaultRegisterFloorHz,
        CancellationToken cancellationToken = default, IProgress<double>? progress = null);

    /// <summary>
    /// Analyzes a WAV read from a stream. Engines that need a file (the Praat reference) get
    /// this default: the stream is copied to a temporary file first.
    /// </summary>
    async Task<AnalysisResult> AnalyzeAsync(Stream wav, double registerFloorHz = AnalysisPostProcessor.DefaultRegisterFloorHz,
        CancellationToken cancellationToken = default, IProgress<double>? progress = null)
    {
        var temp = Path.Combine(Path.GetTempPath(), $"timbratune-analyze-{Guid.NewGuid():N}.wav");
        try
        {
            await using (var file = File.Create(temp)) await wav.CopyToAsync(file, cancellationToken);
            return await AnalyzeAsync(temp, registerFloorHz, cancellationToken, progress);
        }
        finally
        {
            try { File.Delete(temp); } catch (IOException) { }
        }
    }
}
