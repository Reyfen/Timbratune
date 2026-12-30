using System.Diagnostics;
using System.Runtime.Versioning;
using System.Text.Json.Serialization;
using Microsoft.Win32;
using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Core.Storage.Settings;
using Reyfen.Timbratune.Shared.Platform;

namespace Reyfen.Timbratune.Desktop;

internal sealed record AssociationEntry(string Key, string Name, string Value, bool UsesPath = false)
{
    internal string Id => Key + "|" + Name;
}

internal interface IAssociationStore
{
    IEnumerable<AssociationEntry> Entries { get; }
    string? Read(AssociationEntry entry);
    void Write(AssociationEntry entry);
    void Remove(AssociationEntry entry);
}

[JsonSerializable(typeof(Dictionary<string, string>))]
internal partial class AssociationJson : JsonSerializerContext;

/// <summary>Remember only values we wrote. A "Yes" also takes over the app's own entries from an earlier copy, never another app's.</summary>
internal sealed class PortableAssociation(ISettings settings, IAssociationStore store) : ITakeAssociation
{
    internal static readonly SettingKey<Dictionary<string, string>> Owned =
        new("desktop.tmbrEntries", new(), SettingScope.Device, AssociationJson.Default.DictionaryStringString);

    internal static bool Eligible(bool published, string[] args, string? data, string? fakeMic) =>
        published && args.Length == 0 && string.IsNullOrEmpty(data) && string.IsNullOrEmpty(fakeMic);

    internal static IAssociationStore? ForLaunch(string[] args)
    {
        // Both portable publish profiles bundle the entry assembly in the executable.
#pragma warning disable IL3000
        bool published = typeof(PortableAssociation).Assembly.Location.Length == 0;
#pragma warning restore IL3000
        if (!Eligible(published, args, Environment.GetEnvironmentVariable(DataPaths.DataDirEnvVar),
                Environment.GetEnvironmentVariable(FileReplayRecorder.EnvVar)) ||
            Environment.ProcessPath is not { } exe) return null;
        if (OperatingSystem.IsWindows()) return new WindowsStore(exe);
        if (!OperatingSystem.IsLinux()) return null;

        var home = Environment.GetEnvironmentVariable("XDG_DATA_HOME");
        if (string.IsNullOrEmpty(home) || !Path.IsPathFullyQualified(home))
            home = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        if (string.IsNullOrEmpty(home)) return null;
        // An AppImage mount disappears on exit.
        var image = Environment.GetEnvironmentVariable("APPIMAGE");
        var mount = Environment.GetEnvironmentVariable("APPDIR");
        if (!string.IsNullOrEmpty(mount) && exe.StartsWith(mount.TrimEnd('/') + "/", StringComparison.Ordinal)
            && !string.IsNullOrEmpty(image) && Path.IsPathFullyQualified(image) && File.Exists(image))
            exe = image;
        return exe.Any(char.IsControl) ? null : new LinuxStore(home, exe);
    }

    public void Enable() => Apply(install: true);
    public void RefreshPath() => Apply();
    public void Remove() => Apply(remove: true);

    private void Apply(bool install = false, bool remove = false)
    {
        var owned = new Dictionary<string, string>(settings.Get(Owned));
        bool changed = false;
        foreach (var entry in store.Entries)
        {
            if (!install && !remove && !entry.UsesPath) continue;
            bool ours = owned.TryGetValue(entry.Id, out var previous);
            if (!ours && !install) continue;
            try
            {
                var current = store.Read(entry);
                if (ours && current != previous)
                {
                    changed |= owned.Remove(entry.Id);
                    continue;
                }
                if (remove)
                {
                    store.Remove(entry);
                    changed |= owned.Remove(entry.Id);
                }
                else if (ours ? current != entry.Value : current == null || OwnEarlier(entry, current))
                {
                    if (current != entry.Value) store.Write(entry);
                    owned[entry.Id] = entry.Value;
                    changed = true;
                }
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or
                System.Security.SecurityException or System.ComponentModel.Win32Exception)
            {
                Trace.TraceWarning($"Document association unavailable: {ex.Message}");
            }
        }
        if (changed) settings.Set(Owned, owned);
    }

    // The entries with a path live under names only this app uses. The shared ones count when they hold our value.
    private static bool OwnEarlier(AssociationEntry entry, string current) =>
        current == entry.Value || entry.UsesPath && current != Foreign &&
        (!entry.Name.EndsWith(".desktop") || Shape(current) == Shape(entry.Value));

    // Anyone can make a launcher with our file name. Only the program path may differ in ours.
    private static string Shape(string desktop) =>
        string.Join('\n', desktop.Split('\n').Where(line => !line.StartsWith("Exec=")));

    /// <summary>Read's answer for a value of another kind or another owner.</summary>
    internal const string Foreign = "\0";

    internal static AssociationEntry[] WindowsEntries(string exe)
    {
        const string progId = "Reyfen.Timbratune.Take";
        const string classes = @"Software\Classes\";
        const string caps = @"Software\Reyfen\Timbratune\Capabilities";
        return [
            new(classes + progId, "", "Timbratune take"),
            new(classes + progId + @"\DefaultIcon", "", $"\"{exe}\",0", true),
            new(classes + progId + @"\shell\open\command", "", $"\"{exe}\" \"%1\"", true),
            new(classes + @".tmbr\OpenWithProgids", progId, ""),
            new(classes + ".tmbr", "", progId),
            new(caps, "ApplicationName", "Timbratune"),
            new(caps, "ApplicationDescription", "Open and analyze Timbratune voice takes"),
            new(caps + @"\FileAssociations", ".tmbr", progId),
            new(@"Software\RegisteredApplications", "Timbratune", caps)
        ];
    }

    [SupportedOSPlatform("windows")]
    private sealed class WindowsStore(string exe) : IAssociationStore
    {
        public IEnumerable<AssociationEntry> Entries => WindowsEntries(exe);

        public string? Read(AssociationEntry entry)
        {
            using var key = Registry.CurrentUser.OpenSubKey(entry.Key);
            var value = key?.GetValue(entry.Name, null, RegistryValueOptions.DoNotExpandEnvironmentNames);
            if (value != null)
                return key!.GetValueKind(entry.Name) == RegistryValueKind.String ? (string)value : Foreign;
            if (entry.Key == @"Software\Classes\.tmbr")
            {
                using var merged = Registry.ClassesRoot.OpenSubKey(".tmbr");
                if (merged?.GetValue("") != null) return Foreign;
            }
            return null;
        }

        public void Write(AssociationEntry entry)
        {
            using var key = Registry.CurrentUser.CreateSubKey(entry.Key);
            key.SetValue(entry.Name, entry.Value);
        }

        public void Remove(AssociationEntry entry)
        {
            using var key = Registry.CurrentUser.OpenSubKey(entry.Key, writable: true);
            key?.DeleteValue(entry.Name, throwOnMissingValue: false);
        }
    }

    private const string Mime = "application/vnd.reyfen.tmbr";

    internal static string DesktopEntry(string exe)
    {
        if (exe.Any(char.IsControl)) throw new IOException("Invalid desktop entry path");
        var escaped = exe.Replace("\\", @"\\\\").Replace("\"", "\\\\\"").Replace("$", @"\\$")
            .Replace("`", @"\\" + "`").Replace("%", "%%");
        return $"[Desktop Entry]\nType=Application\nName=Timbratune\nNoDisplay=true\n" +
            $"Exec=\"{escaped}\" %f\nMimeType={Mime};\nTerminal=false\n";
    }

    internal static AssociationEntry[] LinuxEntries(string exe) => [
        new("mime/packages", "reyfen-timbratune.xml",
            $"<mime-info xmlns=\"http://www.freedesktop.org/standards/shared-mime-info\"><mime-type type=\"{Mime}\">" +
            "<comment>Timbratune take</comment><glob pattern=\"*.tmbr\" weight=\"90\"/></mime-type></mime-info>"),
        new("applications", "pl.eleanorakagner.timbratune.desktop", DesktopEntry(exe), true)
    ];

    private sealed class LinuxStore(string home, string exe) : IAssociationStore
    {
        public IEnumerable<AssociationEntry> Entries => LinuxEntries(exe);
        private string FileOf(AssociationEntry entry) => Path.Combine(home, entry.Key, entry.Name);

        public string? Read(AssociationEntry entry)
        {
            var file = FileOf(entry);
            if (new FileInfo(file).LinkTarget != null) return Foreign;
            return File.Exists(file) ? File.ReadAllText(file) : null;
        }

        public void Write(AssociationEntry entry)
        {
            Directory.CreateDirectory(Path.Combine(home, entry.Key));
            var file = FileOf(entry);
            var temp = file + "." + Guid.NewGuid().ToString("N");
            try { File.WriteAllText(temp, entry.Value); File.Move(temp, file, true); }
            finally { File.Delete(temp); }
            Refresh(entry);
        }

        public void Remove(AssociationEntry entry)
        {
            File.Delete(FileOf(entry));
            Refresh(entry);
        }

        private void Refresh(AssociationEntry entry)
        {
            bool mime = entry.Key == "mime/packages";
            var tool = mime ? "/usr/bin/update-mime-database" : "/usr/bin/update-desktop-database";
            if (!File.Exists(tool)) return;
            try
            {
                using var process = Process.Start(new ProcessStartInfo(tool) {
                    UseShellExecute = false, ArgumentList = { Path.Combine(home, mime ? "mime" : "applications") }
                });
            }
            catch (System.ComponentModel.Win32Exception ex)
            {
                // The file is in place and must stay recorded as ours.
                Trace.TraceWarning($"Desktop database not refreshed: {ex.Message}");
            }
        }
    }
}
