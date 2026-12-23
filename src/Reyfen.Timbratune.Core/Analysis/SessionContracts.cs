using Reyfen.Timbratune.Core.Analysis.Ceilings;

namespace Reyfen.Timbratune.Core.Analysis;

public interface ILiveAnalysis : IDisposable
{
    void AppendCaptured(ReadOnlySpan<float> samples);
    int SampleCount { get; }
    int AlignedLength(int samples);
    LiveSnapshot Update(bool final = false, int? length = null, bool full = true);
}

internal sealed class CommunitySession(int sampleRate) : ILiveAnalysis
{
    readonly LiveAnalyzer analyzer = new(sampleRate);
    public void AppendCaptured(ReadOnlySpan<float> samples) => analyzer.AppendCaptured(samples);
    public int SampleCount => analyzer.SampleCount;
    public int AlignedLength(int n) => analyzer.AlignedLength(n);
    public LiveSnapshot Update(bool final, int? length, bool full) => analyzer.Update(final, length, full);
    public void Dispose() { }
}
