using Reyfen.Timbratune.Core.Audio;
using SoundFlow.Abstracts.Devices;
using SoundFlow.Backends.MiniAudio;
using SoundFlow.Components;
using SoundFlow.Enums;
using SoundFlow.Providers;
using SoundFlow.Structs;

namespace Reyfen.Timbratune.Audio.SoundFlow;

/// <summary>
/// Owns the one miniaudio engine for the app. Create once, share between the
/// recorder and the player, dispose on exit.
/// </summary>
public sealed class SoundFlowAudio : IDisposable
{
    /// <summary>44.1 kHz mono — what analyze.py converted everything to before analysis.</summary>
    public const int SampleRate = 44100;

    public SoundFlowAudio()
    {
        Engine = new MiniAudioEngine();
    }

    internal MiniAudioEngine Engine { get; }

    public IAudioRecorder CreateRecorder() => new SoundFlowRecorder(Engine);
    public IAudioPlayer CreatePlayer(Func<bool>? useSpeakerTone = null) => new SoundFlowPlayer(Engine, useSpeakerTone);

    public void Dispose() => Engine.Dispose();

    internal static AudioFormat Format(int channels) => new()
    {
        Format = SampleFormat.F32,
        SampleRate = SampleRate,
        Channels = channels,
        Layout = AudioFormat.GetLayoutFromChannels(channels),
    };
}

/// <summary>
/// Captures the default microphone as mono float and streams it into a PCM16 WAV.
/// Locking: <c>_gate</c> serializes Start/Stop; the audio callback only ever takes the small
/// <c>_write</c> lock. The device is started and stopped without holding <c>_write</c>, because
/// miniaudio's start/stop waits for the audio thread (on Android/AAudio it would otherwise
/// deadlock with a callback waiting for the same lock, freezing the UI thread).
/// </summary>
internal sealed class SoundFlowRecorder(MiniAudioEngine engine) : IAudioRecorder, IInputDeviceSelection
{
    public string? InputDeviceName { get; set; }

    public string? ActiveInputDevice { get; private set; }

    public IReadOnlyList<AudioInputDevice> InputDevices()
    {
        lock (_gate)
        {
            engine.UpdateAudioDevicesInfo();
            var devices = new List<AudioInputDevice>();
            foreach (var d in engine.CaptureDevices) devices.Add(new AudioInputDevice(d.Name, d.IsDefault));
            return devices;
        }
    }

    /// <summary>The chosen device if it is connected now, else null (the default). The caller holds <c>_gate</c>.</summary>
    private DeviceInfo? ChosenDevice()
    {
        if (string.IsNullOrEmpty(InputDeviceName)) return null;
        engine.UpdateAudioDevicesInfo();
        foreach (var d in engine.CaptureDevices)
            if (d.Name == InputDeviceName) return d;
        return null;
    }

    private string? DefaultDeviceName()
    {
        foreach (var d in engine.CaptureDevices)
            if (d.IsDefault) return d.Name;
        return null;
    }

    private readonly object _gate = new();
    private readonly object _write = new();
    private AudioCaptureDevice? _device;
    private WavWriter? _writer;

    private volatile Exception? _captureFailure;
    public Exception? CaptureFailure => _captureFailure;
    public bool IsRecording => _device is not null;

    public int SampleRate => SoundFlowAudio.SampleRate;

    public event SamplesCapturedHandler? SamplesCaptured;

    public void Start() => Start(Path.Combine(Path.GetTempPath(), $"timbratune-take-{Guid.NewGuid():N}.wav"));

    private bool _monitor;
    public void StartMonitoring() => Open(null);
    public void Start(string path) => Open(path);
    private void Open(string? path)
    {
        lock (_gate)
        {
            if (_device is not null) throw new InvalidOperationException("The microphone is busy.");
            _captureFailure = null;
            lock (_write)
            {
                _monitor = path == null;
                _writer = path == null ? null : new WavWriter(path, SoundFlowAudio.SampleRate, channels: 1);
            }
            try
            {
                var chosen = ChosenDevice();
                _device = engine.InitializeCaptureDevice(chosen, SoundFlowAudio.Format(1));
                ActiveInputDevice = chosen?.Name ?? DefaultDeviceName();
                _device.OnAudioProcessed += OnSamples;
                _device.Start();
            }
            catch
            {
                Cleanup(deleteFile: true);
                throw;
            }
        }
    }

    public Task<string> StopAsync()
    {
        lock (_gate)
        {
            var path = _writer?.Path ?? throw new InvalidOperationException("Not recording.");
            Cleanup(deleteFile: false);
            if (_captureFailure != null) throw new IOException("Recording interrupted. Check free space and recover the audio.", _captureFailure);
            return Task.FromResult(path);
        }
    }

    public void Cancel()
    {
        lock (_gate) Cleanup(deleteFile: true);
    }

    public void Dispose()
    {
        // Shutdown can interrupt recording. Preserve an unfinished file for recovery.
        lock (_gate) Cleanup(deleteFile: false);
    }

    // Audio thread.
    private void OnSamples(Span<float> samples, Capability capability)
    {
        // Limited to full scale here, as the WAV can't hold more, so listeners (the live analysis)
        // see exactly the saved samples (iOS's measurement mode delivers more than full scale).
        foreach (ref var s in samples)
            s = Math.Clamp(s, -1f, 1f);
        lock (_write)
        {
            if (_monitor) { SamplesCaptured?.Invoke(samples); return; }
            if (_writer is null || _captureFailure != null) return;
            try
            {
                _writer.Write(samples);
                SamplesCaptured?.Invoke(samples);
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
            {
                // A native audio callback must not let a disk error escape.
                _captureFailure = ex;
            }
        }
    }

    /// <summary>Caller holds <c>_gate</c> (never <c>_write</c>): stop the device first, then close the file.</summary>
    private void Cleanup(bool deleteFile)
    {
        if (_device is { } device)
        {
            _device = null;
            device.OnAudioProcessed -= OnSamples;
            try { device.Stop(); } catch (Exception) { /* device may already be gone */ }
            device.Dispose();
        }
        WavWriter? writer;
        lock (_write)
        {
            _monitor = false;
            writer = _writer;
            _writer = null;
        }
        if (writer is null) return;
        var path = writer.Path;
        writer.Dispose();
        if (deleteFile) try { File.Delete(path); } catch (IOException) { }
    }
}

/// <summary>
/// One playback device + one SoundPlayer at a time. Playing a new clip stops
/// the previous one — the "only one player plays" rule from WaveformPlayer.tsx.
/// </summary>
internal sealed class SoundFlowPlayer(MiniAudioEngine engine, Func<bool>? useSpeakerTone) : IAudioPlayer, IReferencePlayer
{
    private readonly object _gate = new();
    private AudioPlaybackDevice? _device;
    private SoundPlayer? _player;
    private volatile ReferenceOutput? _reference;

    public void StartReference(double frequency, ReferenceTone tone, CancellationToken held)
    {
        lock (_gate)
        {
            if (held.IsCancellationRequested) return;
            if (_reference == null)
            {
                UnloadUnlocked();
                var format = SoundFlowAudio.Format(1);
                _device = engine.InitializePlaybackDevice(null, format);
                _reference = new ReferenceOutput(engine, format);
                _device.MasterMixer.AddComponent(_reference);
                _device.Start();
            }
            // Building the first audio device/table can outlive a short press.
            if (!held.IsCancellationRequested) _reference.Hold(frequency, tone, useSpeakerTone?.Invoke() == true);
            if (held.IsCancellationRequested) _reference.Release();
        }
    }

    public void ReleaseReference() => _reference?.Release();
    public void EndPractice() { lock (_gate) { if (_reference != null) UnloadUnlocked(); } }

    private Stream? _stream;
    private StreamDataProvider? _provider;
    private float _volume = 1f;

    public string? CurrentPath { get; private set; }
    public bool IsPlaying => _player?.State == PlaybackState.Playing;
    public TimeSpan Position => _player is { } p ? TimeSpan.FromSeconds(p.Time) : TimeSpan.Zero;
    public TimeSpan Duration => _player is { } p ? TimeSpan.FromSeconds(p.Duration) : TimeSpan.Zero;

    public float Volume
    {
        get => _volume;
        set
        {
            _volume = Math.Clamp(value, 0f, 1f);
            if (_player is not null) _player.Volume = _volume;
        }
    }

    public event EventHandler? PlaybackEnded;

    public void Play(string path)
    {
        lock (_gate)
        {
            UnloadUnlocked();
            // Decode at the clip's own channel count; the device mixes to its output.
            _stream = File.OpenRead(path);
            var clipFormat = AudioFormat.GetFormatFromStream(_stream) ?? SoundFlowAudio.Format(1);
            _stream.Position = 0;
            var format = SoundFlowAudio.Format(clipFormat.Channels is > 0 and <= 2 ? clipFormat.Channels : 2);

            _device = engine.InitializePlaybackDevice(null, format);
            _provider = new StreamDataProvider(engine, _stream);
            _player = new SoundPlayer(engine, format, _provider) { Volume = _volume };
            _player.PlaybackEnded += OnEnded;
            _device.MasterMixer.AddComponent(_player);
            _device.Start();
            _player.Play();
            CurrentPath = path;
        }
    }

    public void Pause()
    {
        lock (_gate) _player?.Pause();
    }

    public void Resume()
    {
        lock (_gate) _player?.Play();
    }

    public void Stop()
    {
        lock (_gate) UnloadUnlocked();
    }

    public void Seek(TimeSpan position)
    {
        lock (_gate) _player?.Seek(position, SeekOrigin.Begin);
    }

    public void Dispose() => Stop();

    private void OnEnded(object? sender, EventArgs e) => PlaybackEnded?.Invoke(this, EventArgs.Empty);

    private void UnloadUnlocked()
    {
        if (_reference != null)
        {
            _device?.MasterMixer.RemoveComponent(_reference);
            _reference.Dispose();
            _reference = null;
        }
        if (_player is not null)
        {
            _player.PlaybackEnded -= OnEnded;
            _player.Stop();
            _device?.MasterMixer.RemoveComponent(_player);
            _player.Dispose();
            _player = null;
        }
        _provider?.Dispose();
        _provider = null;
        if (_device is not null)
        {
            try { _device.Stop(); } catch (Exception) { }
            _device.Dispose();
            _device = null;
        }
        _stream?.Dispose();
        _stream = null;
        CurrentPath = null;
    }
}
