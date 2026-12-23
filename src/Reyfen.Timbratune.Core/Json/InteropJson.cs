using System.Text.Json;
using Reyfen.Timbratune.Core.Analysis;
using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Core.Json;

public static class InteropJson
{
    public static void Write(Stream to, AnalysisResult result) =>
        JsonSerializer.Serialize(to, result, TimbratuneJsonContext.Default.AnalysisResult);
    public static void Write(Stream to, RecordingDetail detail) =>
        JsonSerializer.Serialize(to, detail, TimbratuneJsonContext.Default.RecordingDetail);
    public static AnalysisResult ReadResult(ReadOnlySpan<byte> bytes)
    {
        var result = JsonSerializer.Deserialize(bytes, TimbratuneJsonContext.Default.AnalysisResult)
            ?? throw new InvalidDataException("Missing analysis result.");
        if (result.Detail.Speech is { } speech)
        {
            result.Metrics.Pitch.HasLocalMovementAnalysis = true;
            result.Metrics.Pitch.LocalMovementHz = speech.Ranges.GetValueOrDefault("pitch_sd")?.P50;
        }
        return result;
    }
    public static RecordingDetail ReadDetail(ReadOnlySpan<byte> bytes) =>
        JsonSerializer.Deserialize(bytes, TimbratuneJsonContext.Default.RecordingDetail)
            ?? throw new InvalidDataException("Missing contour.");
}
