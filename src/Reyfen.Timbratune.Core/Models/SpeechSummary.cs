namespace Reyfen.Timbratune.Core.Models;

public sealed record Quartiles(double P25, double P50, double P75, int Count);

/// <summary>Compact display statistics. Raw whole-take measurements remain available for export.</summary>
public sealed class SpeechSummary
{
    public Dictionary<string, Quartiles> Ranges { get; set; } = [];
    public Dictionary<string, List<double?>> MediansBySlice { get; set; } = [];
    public int Rising { get; set; }
    public int Falling { get; set; }
    public int Level { get; set; }
}
