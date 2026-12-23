using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Serialization;
using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Core.Json;

// Source-generated (trim/AOT-friendly, which matters for the future mobile
// heads). snake_case matches the files analyze.py and the Electron app wrote.
[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.SnakeCaseLower,
    NumberHandling = JsonNumberHandling.AllowReadingFromString | JsonNumberHandling.AllowNamedFloatingPointLiterals,
    ReadCommentHandling = JsonCommentHandling.Skip,
    AllowTrailingCommas = true,
    Converters = [typeof(TrendSliceJsonConverter), typeof(PhraseMetricsJsonConverter)])]
[JsonSerializable(typeof(Reyfen.Timbratune.Core.Analysis.AnalysisResult))]
[JsonSerializable(typeof(List<Recording>))]
[JsonSerializable(typeof(RecordingDetail))]
[JsonSerializable(typeof(List<ReferenceVoice>))]
[JsonSerializable(typeof(TakeSeries))]
[JsonSerializable(typeof(TakeExport))]
internal partial class TimbratuneJsonContext : JsonSerializerContext;

public static class TimbratuneJson
{
    // recordings.json is pretty-printed (indent=2, like analyze.py);
    // analysis/<id>.json is compact.
    private static readonly TimbratuneJsonContext Indented = new(new JsonSerializerOptions(TimbratuneJsonContext.Default.Options)
    {
        WriteIndented = true,
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    });

    private static readonly TimbratuneJsonContext Compact = new(new JsonSerializerOptions(TimbratuneJsonContext.Default.Options)
    {
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    });

    public static List<Recording> ReadRecordings(string json) =>
        JsonSerializer.Deserialize(json, Compact.ListRecording) ?? [];

    public static string WriteRecordings(List<Recording> recordings) =>
        JsonSerializer.Serialize(recordings, Indented.ListRecording);

    public static RecordingDetail? ReadDetail(string json) =>
        JsonSerializer.Deserialize(json, Compact.RecordingDetail);

    public static string WriteDetail(RecordingDetail detail) =>
        JsonSerializer.Serialize(detail, Compact.RecordingDetail);

    public static TakeSeries? ReadSeries(Stream json) =>
        JsonSerializer.Deserialize(json, Compact.TakeSeries);

    public static void WriteSeries(Stream json, TakeSeries series) =>
        JsonSerializer.Serialize(json, series, Compact.TakeSeries);

    public static TakeExport? ReadExport(Stream json) =>
        JsonSerializer.Deserialize(json, Compact.TakeExport);

    public static void WriteExport(Stream json, TakeExport export) =>
        JsonSerializer.Serialize(json, export, Compact.TakeExport);

    public static List<ReferenceVoice> ReadReferences(string json) =>
        JsonSerializer.Deserialize(json, Compact.ListReferenceVoice) ?? [];
}
