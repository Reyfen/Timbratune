namespace Reyfen.Timbratune.Shared;

public static class Motion
{
    public static event EventHandler? Paused;
    public static event EventHandler? Resumed;
    public static void Pause() => Paused?.Invoke(null, EventArgs.Empty);
    public static void Resume() => Resumed?.Invoke(null, EventArgs.Empty);
    public static Func<bool>? DesktopPreference { get; set; }
    public static bool Reduced { get; set; }
}
