using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Analysis.Ceilings;
using Reyfen.Timbratune.WindowsEngine;

namespace Reyfen.Timbratune.Android;

sealed class AndroidAnalysis(bool legacy = false, EngineSession? recording = null) : IAnalysisEngine, IPitchPreview
{
    public bool Initialize(Core.Diagnostics.IAppLog log)
    {
        bool ok = EngineSession.VerifyHostExecutable();
        if (!ok) log.Write(Core.Diagnostics.AppLogLevel.Error, "analysis", "Application verification failed.");
        return ok;
    }

    public bool IsAvailable => EngineSession.VerifyHostExecutable();
    public string? UnavailableReason => IsAvailable ? null : "The Android package could not be verified.";
    public bool HasPerceivedWeight => !legacy;
    public ILiveAnalysis StartPitch(int rate) => new EngineSession(rate, pitchOnly: true);
    public ILiveAnalysis StartLive(int rate) => new EngineSession(rate);
    public IAnalysisEngine WithRecording(ILiveAnalysis? live) => new AndroidAnalysis(legacy, (EngineSession?)live);
    public IAnalysisEngine WithFormantMethod(FormantCeilingMethod method) =>
        new AndroidAnalysis(method == FormantCeilingMethod.Legacy);

    public Task<AnalysisResult> AnalyzeAsync(string wavPath, double registerFloorHz = 130,
        CancellationToken cancellationToken = default, IProgress<double>? progress = null) =>
        Task.Run(() =>
        {
            using var fileSession = recording == null ? new EngineSession() : null;
            return (recording ?? fileSession!).AnalyzeFile(wavPath, registerFloorHz, legacy, cancellationToken, progress);
        }, cancellationToken);
}
