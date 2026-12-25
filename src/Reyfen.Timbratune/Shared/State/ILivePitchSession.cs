using Reyfen.Timbratune.Core.Analysis;

namespace Reyfen.Timbratune.Shared.State;

public sealed record PitchFrame(double Time, IReadOnlyList<TimedValue> Line, double? Current)
{
    public static readonly PitchFrame Empty = new(0, [], null);
}

public interface ILivePitchSession : IDisposable
{
    void Append(ReadOnlySpan<float> samples);
    PitchFrame Update();
}
