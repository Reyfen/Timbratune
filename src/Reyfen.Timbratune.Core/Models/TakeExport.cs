namespace Reyfen.Timbratune.Core.Models;

// take.json inside a .tmbr file (see Storage/TakeArchive): everything the take's
// dashboard shows, so a later version can import it without analyzing the audio again.
// A take's folder (Storage/RecordingStore) uses the same shape for its take.json, with the
// detail and series kept in their own files (detail.json, series.json) instead.

public sealed class TakeExport
{
    public const string FormatName = "timbratune-take";

    /// <summary>Version of this layout; bump when a field changes meaning or is removed.</summary>
    public const int CurrentExporterVersion = 1;

    public string Format { get; set; } = FormatName;
    public int ExporterVersion { get; set; } = CurrentExporterVersion;
    /// <summary>Timbratune version that wrote the file, e.g. "0.2.0".</summary>
    public string AppVersion { get; set; } = "";
    /// <summary>UTC, ISO 8601.</summary>
    public string ExportedAt { get; set; } = "";
    /// <summary>The device that exported the .tmbr file (null in a take folder's take.json and in older files).</summary>
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public DeviceDescription? ExportedOn { get; set; }

    public ExportedTake Take { get; set; } = new();
    public ExportedAudio Audio { get; set; } = new();
    public AnalysisSettings Analysis { get; set; } = new();

    /// <summary>The take's metrics: the stat cards, resonance gauges and register cards.</summary>
    public Recording Metrics { get; set; } = new();

    // List display cache. Preserve the legacy raw metric and its export schema.
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public Quartiles? LocalMovement { get; set; }
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingDefault)]
    public bool HasSpeechSummary { get; set; }

    /// <summary>The saved take: 10 ms pitch contour, phrases, register summary, trends (null in a take folder's take.json).</summary>
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public RecordingDetail? Detail { get; set; }

    /// <summary>Per-frame lists: pitch, loudness, hnr, f1, f2, f3, weight, jitter (null in a take folder's take.json).</summary>
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public TakeSeries? Series { get; set; }
}

/// <summary>Exact text at record time. Independent of a rename or later edits to the library.</summary>
public sealed record ReadingSnapshot(string Title, string Text);

public sealed class ExportedTake
{
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public ReadingSnapshot? Reading { get; set; }

    public int Id { get; set; }
    // Local import provenance. Zero denotes a legacy archive without a usable id.
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingDefault)]
    public int? ImportedTakeId { get; set; }
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingDefault)]
    public bool ImportedAudio { get; set; }

    public string? Label { get; set; }
    public string? Note { get; set; }
    public string? Date { get; set; }
    /// <summary>Date and time, ISO 8601 with offset; absent for takes saved before it was kept.</summary>
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public string? RecordedAt { get; set; }
    public double? DurationS { get; set; }
    /// <summary>The file the take was imported from (kept in take folders, left out of exports).</summary>
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public string? SourceFile { get; set; }
    /// <summary>The device it was recorded on (kept through exports); null for imported audio files and older takes.</summary>
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public DeviceDescription? RecordedOn { get; set; }
}

public sealed class ExportedAudio
{
    /// <summary>Name of the WAV entry in the archive.</summary>
    public string File { get; set; } = "";
    public int SampleRate { get; set; }
    public int Channels { get; set; }
    public int BitsPerSample { get; set; }
}

/// <summary>The analysis settings behind the numbers (frame spacing, ranges).</summary>
public sealed class AnalysisSettings
{
    public double PitchFloorHz { get; set; }
    public double PitchCeilingHz { get; set; }
    /// <summary>Pitch frame spacing (s); also the spacing of the formant, weight and contour points.</summary>
    public double PitchStepS { get; set; }
    public double IntensityStepS { get; set; }
    public double HnrStepS { get; set; }
    /// <summary>The take's formant ceiling (Hz): with <see cref="FormantMethod"/> "path", the one of most of the take.</summary>
    public double FormantCeilingHz { get; set; }
    /// <summary>"path" (the ceiling followed the voice, v0.4.0 and later) or "legacy" (5500/5000 Hz); null in older exports.</summary>
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public string? FormantMethod { get; set; }
    /// <summary>The candidate ceilings (Hz) of the path; null otherwise.</summary>
    [System.Text.Json.Serialization.JsonIgnore(Condition = System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingNull)]
    public List<double>? FormantCeilingsHz { get; set; }
    public int FormantCount { get; set; }
    public double FormantWindowS { get; set; }
    public double FormantStepS { get; set; }
    public double RegisterFloorHz { get; set; }
    public double SemitoneRefHz { get; set; }
    /// <summary>Spacing of the trend points (s).</summary>
    public double? TrendStepS { get; set; }
}
