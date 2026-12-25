using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Core.Json;
using Reyfen.Timbratune.Core.Models;

namespace Reyfen.Timbratune.Core.Storage;

public sealed partial class RecordingStore
{
    private string PendingRoot => Path.Combine(Paths.Root, "pending");

    public string BeginCapture(ReadingSnapshot? reading = null)
    {
        var dir = Directory.CreateDirectory(Path.Combine(PendingRoot, Guid.NewGuid().ToString("N")));
        // Preserve the passage even if analysis fails or the app closes mid-take.
        // CommitCapture replaces this stub with the full take.json in the same folder.
        if (reading != null)
        {
            using var stream = File.Create(Path.Combine(dir.FullName, TakeJson));
            TimbratuneJson.WriteExport(stream, new TakeExport { Take = new ExportedTake { Reading = reading } });
        }
        return Path.Combine(dir.FullName, AudioName);
    }

    /// <summary>Find interrupted captures, including files whose WAV header was never finalized.</summary>
    public string? PendingCapture()
    {
        try { return FindPendingCapture(); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    private string? FindPendingCapture()
    {
        if (!Directory.Exists(PendingRoot)) return null;
        foreach (var dir in Directory.EnumerateDirectories(PendingRoot))
        {
            if (!Guid.TryParseExact(Path.GetFileName(dir), "N", out _) ||
                (File.GetAttributes(dir) & FileAttributes.ReparsePoint) != 0) continue;
            var wav = Path.Combine(dir, AudioName);
            try
            {
                if (!File.Exists(wav) || (File.GetAttributes(wav) & FileAttributes.ReparsePoint) != 0) continue;
                using var f = File.Open(wav, FileMode.Open, FileAccess.Read, FileShare.None);
                if (f.Length > 44) return wav;
            }
            catch (IOException) { } // still recording in another instance
        }
        return null;
    }

    private string CaptureFolder(string wav)
    {
        var dir = Path.GetDirectoryName(Path.GetFullPath(wav))!;
        if (!Guid.TryParseExact(Path.GetFileName(dir), "N", out _) ||
            Path.GetDirectoryName(dir) != Path.GetFullPath(PendingRoot) || Path.GetFileName(wav) != AudioName ||
            (File.GetAttributes(dir) & FileAttributes.ReparsePoint) != 0 ||
            (File.GetAttributes(wav) & FileAttributes.ReparsePoint) != 0)
            throw new InvalidOperationException("Unexpected recording location.");
        return dir;
    }

    public void RepairCapture(string wav)
    {
        CaptureFolder(wav);
        using var f = File.Open(wav, FileMode.Open, FileAccess.ReadWrite, FileShare.None);
        Span<byte> header = stackalloc byte[44];
        f.ReadExactly(header);
        if (!header[..4].SequenceEqual("RIFF"u8) || !header[36..40].SequenceEqual("data"u8))
            throw new InvalidDataException("This recording has an unreadable WAV header.");
        WavWriter.Truncate(f, checked((int)((f.Length - 44) / 2)));
    }

    /// <summary>Publish all four files together. A failed write or rename leaves the original in pending.</summary>
    public Recording CommitCapture(string wav, Recording entry, RecordingDetail detail, TakeSeries? series)
    {
        var dir = CaptureFolder(wav);
        var metadata = Path.Combine(dir, TakeJson);
        if (File.Exists(metadata) && !File.GetAttributes(metadata).HasFlag(FileAttributes.ReparsePoint))
        {
            using var input = File.OpenRead(metadata);
            entry.Reading = TimbratuneJson.ReadExport(input)?.Take?.Reading;
            if (entry.Reading is { } passage) entry.Label = passage.Title;
        }
        if (_storage is not FileSystemTakeStorage files)
        {
            var added = Add(entry, detail, wav, series);
            File.Delete(metadata);
            File.Delete(wav);
            Directory.Delete(dir);
            return added;
        }
        lock (_gate)
        {
            Directory.CreateDirectory(files.TakesDir);
            entry.Id = NextIdUnlocked();
            var staging = new RecordingStore(new FileSystemTakeStorage(PendingRoot), Paths);
            staging.WriteTakeUnlocked(Path.GetFileName(dir), entry, detail, series);
            var name = $"{entry.Id:000} {SafeName(entry.Label)}".TrimEnd();
            var target = name;
            for (int i = 2; Directory.Exists(Path.Combine(files.TakesDir, target)); i++)
                target = $"{name} ({i})";
            Directory.Move(dir, Path.Combine(files.TakesDir, target));
            SetPaths(entry, target);
            return entry;
        }
    }
}
