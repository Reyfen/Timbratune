using System.Collections.Concurrent;
using System.Diagnostics;
using Reyfen.Timbratune.Acoustics;
using SoundFlow.Abstracts.Devices;
using SoundFlow.Backends.MiniAudio;
using SoundFlow.Enums;
using SoundFlow.Structs;

namespace TimbraTune.WeightLive;

// One writer. A published prefix never changes, including while it is being scored.
internal sealed class LiveTake
{
    readonly float[] audio = new float[Engine.Limit];
    int count;
    public int Count => Volatile.Read(ref count);
    public double Seconds => Count / (double)Engine.Rate;
    public bool Full => Count == Engine.Limit;
    public readonly ConcurrentQueue<Sample> Updates = new();
    public readonly List<double> Times = new();
    public readonly List<(int end, double pre, double total, double age)> Diagnostics = new();
    public int Skipped { get; private set; }
    public int Windows { get; private set; }

    public void Append(ReadOnlySpan<float> samples)
    {
        int start = Count, n = Math.Min(samples.Length, audio.Length - start);
        for (int i = 0; i < n; i++)
            audio[start + i] = float.IsFinite(samples[i]) ? Math.Clamp(samples[i], -1, 1) : 0;
        Volatile.Write(ref count, start + n);
    }

    public double Level()
    {
        int end = Count;
        float peak = 0;
        for (int i = Math.Max(0, end - 2205); i < end; i++) peak = Math.Max(peak, Math.Abs(audio[i]));
        return 20 * Math.Log10(Math.Max(peak, 1e-5));
    }

    double[] Copy(int end, int length)
    {
        double[] x = new double[length];
        for (int i = 0; i < length; i++) x[i] = audio[end - length + i];
        return x;
    }

    // The sample clock, not the UI clock, defines the window. Never queue old speech.
    public async Task Stream(Engine engine, CancellationToken stopping, CancellationToken closed)
    {
        int next = Engine.Window;
        while (!stopping.IsCancellationRequested)
        {
            int available = Count;
            if (available < next)
            {
                await Task.Delay(8, closed).ConfigureAwait(false);
                continue;
            }
            int end = available / Engine.Step * Engine.Step;
            Skipped += (end - next) / Engine.Step;
            next = end + Engine.Step;
            var result = await engine.Score(Copy(end, Engine.Window), closed).ConfigureAwait(false);
            Windows++;
            Times.Add(result.Compute);
            Diagnostics.Add((end, result.FrontEnd, result.Compute, result.Age));
            // A pause creates a gap. Do not present an old estimate as current speech.
            bool active = result.Score.HasValue && result.Age <= .55 && Count - end < Engine.Rate * .5;
            Updates.Enqueue(new(end / (double)Engine.Rate, active ? result.Score : null, active ? result.Pitch : null));
        }
    }

    public Task<Reading> Final(Engine engine, CancellationToken closed) =>
        engine.Score(Copy(Count, Count), closed);

    public static float[] Example(bool sustained = false)
    {
        var path = Path.GetFullPath(Path.Combine(Engine.Bench(), "../../tests/Reyfen.Timbratune.Core.Tests/Fixtures"));
        var result = new List<float>();
        foreach (var name in new[] { "f294", "m311", "f339", "m345" })
        {
            using var f = File.OpenRead(Path.Combine(path, "vctk_" + name + ".wav"));
            var sound = WavDecoder.Decode(f);
            if (Math.Round(sound.SamplingFrequency) != Engine.Rate) throw new InvalidDataException("Unexpected demo rate.");
            foreach (var v in sound.ToMono()) result.Add((float)v);
            if (name == "f294") result.AddRange(new float[Engine.Rate * 2]);
        }
        if (sustained)
        {
            // Assemble continuously voiced passages for a higher-cost timing check.
            var busy = new List<float>();
            foreach (var (start, stop) in new (double, double)[] { (1, 2.1), (3.8, 4.9), (6.8, 9.1), (12.7, 13.8), (19.1, 21.1), (28, 29.9) })
                busy.AddRange(result.GetRange((int)(start * Engine.Rate), (int)((stop - start) * Engine.Rate)));
            result = Enumerable.Repeat(busy, 5).SelectMany(part => part).ToList();
        }
        return result.Take(Engine.Rate * 38).ToArray();
    }

    public async Task Replay(float[] samples, CancellationToken cancel)
    {
        var timer = Stopwatch.StartNew();
        while (Count < samples.Length && !cancel.IsCancellationRequested)
        {
            int end = Math.Min(samples.Length, (int)(timer.Elapsed.TotalSeconds * 100) * 441);
            while (Count < end) Append(samples.AsSpan(Count, Math.Min(441, end - Count)));
            await Task.Delay(4).ConfigureAwait(false);
        }
    }
}

internal readonly record struct Sample(double Time, double? Weight, double? Pitch);

internal sealed class Microphones : IDisposable
{
    readonly MiniAudioEngine engine = new();
    AudioCaptureDevice? device;
    LiveTake? take;
    public DeviceInfo[] Inputs => engine.CaptureDevices.ToArray();

    public void Start(DeviceInfo? input, LiveTake live)
    {
        try
        {
            take = live;
            device = engine.InitializeCaptureDevice(input, new AudioFormat
            {
                Format = SampleFormat.F32,
                SampleRate = Engine.Rate,
                Channels = 1,
                Layout = AudioFormat.GetLayoutFromChannels(1)
            });
            device.OnAudioProcessed += Capture;
            device.Start();
        }
        catch { Stop(); throw; }
    }

    void Capture(Span<float> buffer, Capability _) => take?.Append(buffer);

    public void Stop()
    {
        if (device is not { } current) return;
        device = null;
        current.OnAudioProcessed -= Capture;
        try { current.Stop(); }
        finally { current.Dispose(); take = null; }
    }

    public void Dispose()
    {
        try { Stop(); }
        finally { engine.Dispose(); }
    }
}
