using System.Globalization;

namespace Reyfen.Timbratune.Core.Domain;

// Port of dashboard-react/src/zones.ts — reference zones for voice
// feminization (gentle guidance, not law).
//
// CRITICAL COLOR CONVENTION (the meaning is fixed; the actual color per key
// comes from the active theme's Zone* brushes):
//   Masc    = MASCULINE / deeper gendered end ONLY (never "needs work")
//   Fem     = good / feminine end
//   Neutral = neutral / mid ("butter")
//   Grow    = neutral "room to grow" for skill metrics (breathy/rough/flat)
//   Soft / Comfy / Strong = loudness only

public enum ZoneColorKey { Masc, Fem, Neutral, Grow, Soft, Comfy, Strong }

/// <summary>A zone covers [From, To).</summary>
public sealed record Zone(double From, double To, ZoneColorKey Color, string Name);

public static class Zones
{
    public static readonly IReadOnlyList<Zone> Pitch =
    [
        new(75, 145, ZoneColorKey.Masc, "masc"),
        new(145, 165, ZoneColorKey.Neutral, "neutral"),
        new(165, 260, ZoneColorKey.Fem, "fem"),
    ];

    // Resonance — grounded on VCTK American speakers (see zones.ts for the
    // derivation). Blue = deeper (lower) only; pink = brighter (higher).
    public static readonly IReadOnlyList<Zone> F2 =
    [
        new(1100, 1340, ZoneColorKey.Masc, "deeper"),
        new(1340, 1420, ZoneColorKey.Neutral, "neutral"),
        new(1420, 2200, ZoneColorKey.Fem, "bright"),
    ];

    /// <summary>
    /// Perceived size (apparent vocal-tract length, cm), from the norms through this engine (RESONANCE-PLAN F8):
    /// per-speaker medians of EARS and VTR readings, women 15.5–15.7 cm (90 % below 16.6–16.8), men 18.5–18.7 cm
    /// (90 % above 17.3). Smaller reads lighter and more feminine.
    /// </summary>
    public static readonly IReadOnlyList<Zone> Size =
    [
        new(13, 16.6, ZoneColorKey.Fem, "smaller"),
        new(16.6, 17.4, ZoneColorKey.Neutral, "neutral"),
        new(17.4, 21, ZoneColorKey.Masc, "larger"),
    ];

    public static readonly IReadOnlyList<Zone> F3 =
    [
        new(2100, 2560, ZoneColorKey.Masc, "deeper"),
        new(2560, 2700, ZoneColorKey.Neutral, "neutral"),
        new(2700, 3400, ZoneColorKey.Fem, "bright"),
    ];

    public static readonly IReadOnlyList<Zone> Loudness =
    [
        new(45, 55, ZoneColorKey.Soft, "soft"),
        new(55, 65, ZoneColorKey.Comfy, "comfy"),
        new(65, 78, ZoneColorKey.Strong, "strong"),
    ];

    // SD of pitch — how much your melody moves. Higher = more expressive.
    public static readonly IReadOnlyList<Zone> PitchSd =
    [
        new(0, 6, ZoneColorKey.Grow, "steady"),
        new(6, 15, ZoneColorKey.Neutral, "varied"),
        new(15, 80, ZoneColorKey.Fem, "expressive"),
    ];

    // HNR — clarity vs. breathiness.
    public static readonly IReadOnlyList<Zone> Hnr =
    [
        new(0, 10, ZoneColorKey.Grow, "breathy"),
        new(10, 18, ZoneColorKey.Neutral, "clear-ish"),
        new(18, 35, ZoneColorKey.Fem, "clear"),
    ];

    // Jitter — LOWER is better, so the steady end is pink.
    public static readonly IReadOnlyList<Zone> Jitter =
    [
        new(0, 1, ZoneColorKey.Fem, "steady"),
        new(1, 2, ZoneColorKey.Neutral, "okay"),
        new(2, 6, ZoneColorKey.Grow, "rough"),
    ];

    // Vocal weight (corrected H1*–A3*): SMALLER = lighter (feminine). Weight
    // does not gender-separate reliably — read it as your own change over time.
    public static readonly IReadOnlyList<Zone> Weight =
    [
        new(0, 10, ZoneColorKey.Fem, "light"),
        new(10, 12.5, ZoneColorKey.Neutral, "overlap"),
        new(12.5, 20, ZoneColorKey.Masc, "heavy"),
    ];

    // Display guides only. The estimator and stored values are continuous.
    public static readonly IReadOnlyList<Zone> PerceivedWeight =
    [
        new(1, 3.4, ZoneColorKey.Fem, "light"),
        new(3.4, 4.6, ZoneColorKey.Neutral, "medium"),
        new(4.6, 7, ZoneColorKey.Masc, "heavy"),
    ];

    // In-register melody (semitones SD). Expressiveness, not gendered — no blue.
    public static readonly IReadOnlyList<Zone> Melody =
    [
        new(0, 2, ZoneColorKey.Grow, "flat"),
        new(2, 3.5, ZoneColorKey.Neutral, "natural"),
        new(3.5, 7, ZoneColorKey.Fem, "lively"),
    ];

    /// <summary>
    /// The zone containing <paramref name="v"/>, or null when v is null.
    /// </summary>
    /// <remarks>Outside the plotted limits, match the outer bands used by live charts.</remarks>
    public static Zone? ZoneOf(IReadOnlyList<Zone> zones, double? v)
    {
        if (v is not { } value || !double.IsFinite(value) || zones.Count == 0) return null;
        if (value < zones[0].From) return zones[0];
        foreach (var z in zones)
            if (value >= z.From && value < z.To) return z;
        return zones[^1];
    }

    /// <summary>zones.ts fmt(): "—" for null, else the number (up to two decimals) plus unit.</summary>
    public static string Fmt(double? v, string unit = "") =>
        v is { } value && double.IsFinite(value)
            ? (Math.Abs(value) < .005 ? 0 : value).ToString("0.##", CultureInfo.CurrentCulture) + unit
            : "—";
}
