namespace Reyfen.Timbratune.Shared;

/// <summary>Presentation only. Registry IDs and saved columns keep their original ordering.</summary>
internal static class MetricOrder
{
    public const int Pitch = 2;

    public static int Priority(string name) => name switch
    {
        "size" => 0,
        "perceived_weight" or "weight" => 1,
        "pitch" => Pitch,
        "pitch_sd" => 3,
        _ => 4
    };
}
