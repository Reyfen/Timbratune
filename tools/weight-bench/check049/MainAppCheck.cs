using System.Diagnostics;
using System.Text.Json;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Media.Imaging;
using Microsoft.Extensions.DependencyInjection;
using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Shell;
using Reyfen.Timbratune.Features.Record;
using Reyfen.Timbratune.Features.LiveMonitor;

namespace Reyfen.Timbratune.Desktop;

// Opt-in local test build only. Exercise the app's commands with a paced replay, no hardware input.
internal static class MainAppCheck
{
    internal static int Run(AppBuilder builder, IServiceProvider services, string[] args)
    {
        if (args.Length != 3 || !File.Exists(args[1]) || Directory.Exists(args[2]))
            throw new ArgumentException("Supply an existing mono WAV and a new output directory.");
        string folder = Path.GetFullPath(args[2]);
        Directory.CreateDirectory(folder);
        Environment.SetEnvironmentVariable(DataPaths.DataDirEnvVar, Path.Combine(folder, "data"));
        Environment.SetEnvironmentVariable(FileReplayRecorder.EnvVar, Path.GetFullPath(args[1]));
        if (services.GetRequiredService<IAudioRecorder>() is not FileReplayRecorder)
            throw new InvalidOperationException("File replay required.");
        int exit = 1;
        var lifetime = new ClassicDesktopStyleApplicationLifetime();
        builder.SetupWithLifetime(lifetime);
        var window = lifetime.MainWindow ?? throw new InvalidOperationException();
        window.WindowStartupLocation = WindowStartupLocation.Manual;
        window.Position = new PixelPoint(-20000, -20000);
        window.ShowInTaskbar = window.ShowActivated = false;
        window.Width = 1190;
        window.Height = 920;
        window.Opened += async (_, _) =>
        {
            try
            {
                await Test(window, services, folder, 23);
                string repeat = Directory.CreateDirectory(Path.Combine(folder, "repeat")).FullName;
                window.Width = 1000;
                window.Height = 720;
                await Test(window, services, repeat, 12);
                exit = 0;
            }
            catch (Exception ex) { File.WriteAllText(Path.Combine(folder, "error.log"), ex.ToString()); }
            finally { lifetime.Shutdown(); }
        };
        lifetime.Start([]);
        return exit;
    }

    private static async Task Test(Window window, IServiceProvider services, string folder, int seconds)
    {
        var shell = services.GetRequiredService<ShellViewModel>();
        var recorder = services.GetRequiredService<RecordingManager>();
        var frames = new List<double>();
        var points = new HashSet<double>();
        var pitch = new HashSet<string>();
        var size = new HashSet<string>();
        void Snapshot(string name)
        {
            using var image = new RenderTargetBitmap(new PixelSize((int)window.Bounds.Width, (int)window.Bounds.Height));
            image.Render((Visual)window.Content!);
            image.Save(Path.Combine(folder, name+".png"), new PngBitmapEncoderOptions());
        }

        await Task.Delay(1300);
        Snapshot("ready");
        await shell.Record.StartCommand.ExecuteAsync(null);
        if (!recorder.IsRecording) throw new InvalidOperationException(shell.Record.ErrorDetail);
        var timer = Stopwatch.StartNew();
        void Frame(TimeSpan _)
        {
            if (!recorder.IsRecording) return;
            frames.Add(timer.Elapsed.TotalMilliseconds);
            window.RequestAnimationFrame(Frame);
        }
        window.RequestAnimationFrame(Frame);
        double start = 0, end = 0;
        while (timer.Elapsed.TotalSeconds < seconds)
        {
            await Task.Delay(40);
            if (shell.LiveMonitor.Timelines is not { } live) continue;
            var w = live.Timelines.Single(t => t.IsWeight);
            var s = live.Timelines.Single(t => t.Unit == "cm");
            if (w.Line.LastOrDefault() is { T: >0 } v && double.IsFinite(v.Value))
                points.Add(v.T);
            if (live.WindowPitch.Length > 0) pitch.Add(live.WindowPitch);
            if (s.ValueText.Length > 0) size.Add(s.ValueText);
            if (timer.Elapsed.TotalSeconds > 8 && start == 0 && live.WindowPitch.Length > 0 && s.ValueText.Length > 0)
            {
                start = timer.Elapsed.TotalMilliseconds;
                Snapshot("live");
                end = timer.Elapsed.TotalMilliseconds;
            }
        }
        var cost = Stopwatch.StartNew();
        await shell.Record.StopCommand.ExecuteAsync(null);
        cost.Stop();
        if (shell.Record.IsError) throw new InvalidOperationException(shell.Record.ErrorDetail);
        window.Height = 1050;
        await Task.Delay(420);
        Snapshot("saved");
        var take = shell.Details.Active?.Recording ?? throw new InvalidOperationException("No selected take");
        var dt = frames.Skip(1).Zip(frames).Where(p => p.First < start || p.Second > end).Select(p => p.First - p.Second).Order().ToArray();
        var steady = frames.Skip(1).Zip(frames).Where(p => p.Second >= 3000 && (p.First < start || p.Second > end))
            .Select(p => p.First - p.Second).Order().ToArray();
        var summary = new
        {
            windows = points.Count, pitchChanges = pitch.Count, sizeChanges = size.Count,
            fps = 1000 / dt.Average(), p95ms = dt[(int)(dt.Length * .95)], max = dt.Last(), over50 = dt.Count(x => x > 50),
            steadyP95ms = steady[(int)(steady.Length * .95)], steadyMaxMs = steady.Last(),
            firstFrameMs = frames[0],
            stalls = frames.Skip(1).Zip(frames).Where(p => p.First < start || p.Second > end)
                .Where(p => p.First - p.Second > 50).Select(p => new { atMs = (int)p.Second, gapMs = (int)(p.First - p.Second) }),
            stopMs = cost.ElapsedMilliseconds, take.Weight, take.Pitch, take.Formants, take.DurationS
        };
        File.WriteAllText(Path.Combine(folder, "summary.json"), JsonSerializer.Serialize(summary, new JsonSerializerOptions { WriteIndented = true }));
        if (shell.Details.Active?.ShowWeightLine != true || start == 0 || points.Count < seconds - 3 || pitch.Count < 3 || size.Count < 2 || take.Weight?.Score is null || take.Formants.VtlCm == null ||
            take.Pitch.VoicedMedianHz == null || dt.Last() > 150)
            throw new InvalidOperationException("Incomplete replay or render stall");
    }
}
