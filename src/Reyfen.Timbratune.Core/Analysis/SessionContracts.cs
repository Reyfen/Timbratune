using Reyfen.Timbratune.Core.Analysis.Ceilings;

namespace Reyfen.Timbratune.Core.Analysis;

public interface ILiveAnalysis : IDisposable
{
    void AppendCaptured(ReadOnlySpan<float> samples);
    int SampleCount { get; }
    int AlignedLength(int samples);
    LiveSnapshot Update(bool final = false, int? length = null, bool full = true);
}

internal sealed class CommunitySession(int sampleRate, bool adaptWeight = false) : ILiveAnalysis
{
    readonly LiveAnalyzer analyzer = new(sampleRate);
    public void AppendCaptured(ReadOnlySpan<float> samples) => analyzer.AppendCaptured(samples);
    public int SampleCount => analyzer.SampleCount;
    public int AlignedLength(int n) => analyzer.AlignedLength(n);
    public LiveSnapshot Update(bool final, int? length, bool full)
    {
        var snapshot = analyzer.Update(final, length, full);
        if (!adaptWeight) return snapshot;
        if (snapshot.Result is { } result) CommunityWeight.Mark(result);
        return snapshot with { WeightReading = new(CommunityWeight.Estimator) };
    }
    public void Dispose() { }
}
