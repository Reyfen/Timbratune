using System.Reflection;

namespace Reyfen.Timbratune.Shared;

/// <summary>What the app says about itself: version, credits and links.</summary>
public static class AppInfo
{
    /// <summary>Product version written to .tmbr files. Public releases use three fields.</summary>
    public static string Version => Core.Storage.TakeArchive.AppVersion;

    /// <summary>Build number for the footer and settings, including the internal revision.</summary>
    public static string VersionText { get; } = "v" + DisplayVersion();

    private static string DisplayVersion()
    {
        var product = Version;
        // A development version already includes its revision. For release builds,
        // use the file revision only if it belongs to this exact public version.
        var file = typeof(AppInfo).Assembly.GetCustomAttribute<AssemblyFileVersionAttribute>()?.Version;
        return System.Version.TryParse(file, out var build) && build.Revision >= 0 &&
               build.ToString(3) == product ? file! : product;
    }

    /// <summary>Footer credit shared by all platforms.</summary>
    public static string CreditsText => $"Timbratune {VersionText} · by Reyfen";

    /// <summary>What tapping a metric card offers.</summary>
    public static string CompareHint(bool referenceVoices) => referenceVoices
        ? "tap to see how you compare to real voices 🔍"
        : "tap to compare with your other takes 🔍";
}
