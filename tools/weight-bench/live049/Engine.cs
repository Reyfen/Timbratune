using System.Diagnostics;
using System.Text;
using System.Text.Json;
using Reyfen.Timbratune.Acoustics;
using Reyfen.Timbratune.Core.Analysis.Tracks;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;

namespace TimbraTune.WeightLive;

internal sealed record Reading(double? Score, double? Pitch, double Age, int Voiced, double Compute, double FrontEnd = 0);
internal sealed class Engine(string? benchRoot = null) : IDisposable
{
    public const int Rate = 44100;
    public const int Limit = 180 * Rate;
    public const int Window = 2 * Rate;
    public const int Step = Rate / 5;
    public static string Bench()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir != null; dir = dir.Parent)
            foreach (var folder in new[] { dir.FullName, Path.Combine(dir.FullName, "tools", "weight-bench") })
                if (File.Exists(Path.Combine(folder, "live049", "worker.py"))) return folder;
        throw new DirectoryNotFoundException("Keep the app in the TimbraTune project folder.");
    }

    private readonly Process process = new();
    private readonly StringBuilder errors = new();

    public async Task Initialize(CancellationToken cancel)
    {
        string local = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Programs", "Python", "Python311", "python.exe");
        var start = new ProcessStartInfo(Environment.GetEnvironmentVariable("TIMBRATUNE_PYTHON") ??
            (File.Exists(local) ? local : "python"))
        {
            WorkingDirectory = benchRoot ?? Bench(),
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            ArgumentList = { "-I", "-B", "-u", "live049/worker.py" }
        };
        process.StartInfo = start;
        process.ErrorDataReceived += (_, e) =>
        {
            if (string.IsNullOrEmpty(e.Data)) return;
            lock (errors)
            {
                errors.AppendLine(e.Data);
                if (errors.Length > 4096) errors.Remove(0, errors.Length - 4096);
            }
        };
        process.Start();
        process.BeginErrorReadLine();
        if (await Reply(cancel) != "ready") throw new InvalidDataException("Unexpected weight worker version.");
    }

    async Task<string> Reply(CancellationToken cancel)
    {
        var line = await process.StandardOutput.ReadLineAsync(cancel);
        if (line != null) return line;
        await process.WaitForExitAsync(cancel);
        lock (errors) throw new InvalidOperationException("Weight worker stopped. " + errors.ToString().Trim());
    }

    // One background consumer. No feature extraction or pipe traffic on the input or UI thread.
    public async Task<Reading> Score(double[] samples, CancellationToken cancel)
    {
        var clock = Stopwatch.StartNew();
        using var cores = Reyfen.Timbratune.Acoustics.Numerics.Parallelism.Limit(Math.Clamp(Environment.ProcessorCount / 2, 1, 6));
        var rows = SavedTrackProvider.Measure(new Sound(samples, Rate), TrackSet.WeightFrames).Derived.WeightFrames;
        if (rows.Count == 0) return new(null, null, 0, 0, clock.Elapsed.TotalMilliseconds);
        cancel.ThrowIfCancellationRequested();
        using var buffer = new MemoryStream(8 + samples.Length * 8 + rows.Count * 96);
        using var writer = new BinaryWriter(buffer);
        writer.Write(samples.Length);
        writer.Write(rows.Count);
        writer.Write(System.Runtime.InteropServices.MemoryMarshal.AsBytes(samples.AsSpan()));
        foreach (var w in rows)
        {
            writer.Write(w.T); writer.Write(w.F0); writer.Write(w.F1); writer.Write(w.F2);
            writer.Write(w.F3); writer.Write(w.B1); writer.Write(w.B2); writer.Write(w.B3);
            writer.Write(w.H1); writer.Write(w.A3); writer.Write(w.K3);
            writer.Write(WeightModule.CorrectedH1A3(w, Rate));
        }
        double pre = clock.Elapsed.TotalMilliseconds;
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        limit.CancelAfter(TimeSpan.FromSeconds(samples.Length <= Window ? 10 : 120));
        var input = process.StandardInput.BaseStream;
        await input.WriteAsync(buffer.GetBuffer().AsMemory(0, (int)buffer.Length), limit.Token);
        await input.FlushAsync(limit.Token);
        var reply = await Reply(limit.Token);
        var result = JsonSerializer.Deserialize<Reading>(reply) ?? throw new InvalidDataException("Empty score");
        if (result.Score is < 1 or > 7) throw new InvalidDataException("Invalid score");
        return result with { Compute = clock.Elapsed.TotalMilliseconds, FrontEnd = pre };
    }

    public void Dispose()
    {
        try
        {
            if (!process.HasExited)
            {
                process.StandardInput.Close();
                if (!process.WaitForExit(600)) process.Kill();
            }
        }
        catch (InvalidOperationException) { }
        finally { process.Dispose(); }
    }
}
