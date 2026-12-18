using System.Diagnostics;
using System.Text.Json;
using Avalonia;
using Avalonia.Media.Imaging;

namespace TimbraTune.WeightLive;

internal sealed partial class LiveWindow
{
    readonly List<(double time, double dt)> frames = new();
    double previous;
    void Stamp()
    {
        var now = clock.Elapsed.TotalMilliseconds;
        if (previous > 0) frames.Add((now, now - previous));
        previous = now;
    }

    void Capture(string name)
    {
        using var img = new RenderTargetBitmap(new PixelSize((int)Bounds.Width, (int)Bounds.Height));
        img.Render((Avalonia.Visual)Content!);
        img.Save(Path.Combine(check!, name + ".png"), new PngBitmapEncoderOptions());
    }

    // Exercise the same start, callback buffer, scoring and stop paths. The input is a paced file.
    // Device enumeration is optional. No physical input or playback is started.
    async Task CheckRun()
    {
        try
        {
            await Task.Delay(320);
            Capture("ready");
            await Start(true);
            await Task.Delay(5200);
            var captureStart = clock.Elapsed.TotalMilliseconds;
            Capture("speech");
            var captureEnd = clock.Elapsed.TotalMilliseconds;
            while (monitor.Mode == Mode.Live && clock.Elapsed.TotalSeconds < 50) await Task.Delay(50);
            await finishing;
            if (monitor.Mode != Mode.Done) throw new InvalidOperationException("Demo did not complete");
            await Task.Delay(250);
            Capture("whole");
            double Q(IEnumerable<double> x, double q) => x.Order().ElementAt((int)((x.Count() - 1) * q));
            var live = take!;
            // Include the beginning and the end. Separate the one PNG encoder callback.
            var dt = frames.Where(x => x.time < captureStart || x.time - x.dt > captureEnd).Select(x => x.dt).ToArray();
            var valid = monitor.Points.Where(q => q.Weight.HasValue).ToArray();
            File.WriteAllText(Path.Combine(check!, "times.csv"), "end,features,total,age\n" +
                string.Join("\n", live.Diagnostics.Select(x => FormattableString.Invariant($"{x.end},{x.pre},{x.total},{x.age}"))));
            var result = new
            {
                devicesListed = devices.Length,
                samples = live.Count,
                live.Windows,
                live.Skipped,
                nonEmpty = valid.Length,
                quiet = monitor.Points.Count(p => p.Time >= 10.2 && p.Time <= 11.8 && p.Weight == null),
                first = valid[0].Time,
                min = valid.Min(v => v.Weight),
                max = valid.Max(v => v.Weight),
                medianMs = Q(live.Times, .5),
                p95Ms = Q(live.Times, .95),
                worstMs = live.Times.Max(),
                firstHalfSecond = frames.Count(x => x.time < 500),
                allFrameMax = frames.Max(x => x.dt),
                frames = dt.Length,
                fps = 1000 / dt.Average(),
                p95FrameMs = Q(dt, .95),
                worstFrameMs = dt.Max(),
                over50 = dt.Count(x => x > 50),
                over100 = dt.Count(x => x > 100),
                monitor.Draws,
                final = monitor.Final
            };
            File.WriteAllText(Path.Combine(check!, "stats.json"), JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented = true }));
            if (live.Count != 38 * Engine.Rate || valid.Length < (Program.Sustained ? 175 : 80) || (!Program.Sustained && result.quiet < 4) || result.fps < 25 ||
               result.over50 > 0 || live.Skipped > 0 || result.final?.Score == null)
                throw new InvalidDataException("Replay gates failed. See stats.json.");
            // A second take ends before the first score. It must not reuse a previous result.
            await Start(true);
            await Task.Delay(350);
            await Stop();
            if (monitor.Final != null || monitor.Points.Count != 0 || monitor.Mode != Mode.Done)
                throw new InvalidDataException("Stale results after restart.");
            Close();
        }
        catch (Exception ex) { Fail(ex); }
    }
}
