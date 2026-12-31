using System.Diagnostics;
using Reyfen.Timbratune.Shared.State;
using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Services;
using Reyfen.Timbratune.Shared.Platform;

namespace Reyfen.Timbratune.Features.PitchMatch;

/// <summary>Transient monitoring. A bounded ring decouples capture from the pitch worker.</summary>
public sealed class PitchMatchManager(IAudioRecorder input, IAudioPlayer output, PlaybackService player,
    IPermissions permissions, Func<int, ILivePitchSession> openSession) : IDisposable
{
    private readonly object _gate = new();
    private readonly float[] _ring = new float[96000];
    private int _length;
    private PitchFrame _frame = PitchFrame.Empty;
    public PitchFrame Frame => Volatile.Read(ref _frame);
    private long _quietUntil, _lastBlock;
    private bool _monitoring;
    private int _session;
    private CancellationTokenSource? _stop;
    private readonly SemaphoreSlim _outputGate = new(1, 1);
    private int _tone;
    private CancellationTokenSource? _held;
    private Task<bool>? _permission;

    /// <summary>The microphone failed to open, or has delivered no audio for a second. False while permission is being asked.</summary>
    public bool LostMicrophone
    {
        get
        {
            if (_permission != null) return false;
            if (!_monitoring) return true;
            lock (_gate) return Stopwatch.GetElapsedTime(_lastBlock).TotalSeconds > 1;
        }
    }

    public async Task<string> StartAsync()
    {
        var session = ++_session;
        if (_monitoring) return "Listening";
        player.Stop();
        try
        {
            _permission ??= permissions.RequestMicrophoneAsync();
            var allowed = await _permission;
            if (session != _session) return "";
            _permission = null;
            if (!allowed) return "Microphone access denied";
            if (input.IsRecording) return "Microphone in use";
            // Permission may complete while the user is holding a target.
            lock (_gate)
            {
                _length = 0;
                _lastBlock = 0;
                Volatile.Write(ref _frame, PitchFrame.Empty);
            }
            input.SamplesCaptured += Capture;
            input.StartMonitoring();
            lock (_gate) _lastBlock = Stopwatch.GetTimestamp();
            _monitoring = true;
            _stop = new CancellationTokenSource();
            var token = _stop.Token;
            var rate = input.SampleRate;
            _ = Task.Run(() => MonitorAsync(rate, token), token);
            return "Listening";
        }
        catch (Exception)
        {
            _permission = null;
            input.SamplesCaptured -= Capture;
            return "Microphone unavailable";
        }
    }

    private void Capture(ReadOnlySpan<float> block)
    {
        lock (_gate)
        {
            // Preserve wall time through a held reference, but keep its sound out of analysis.
            if (_length + block.Length > _ring.Length) _length = 0;
            var count = Math.Min(block.Length, _ring.Length);
            var target = _ring.AsSpan(_length, count);
            if (Stopwatch.GetTimestamp() < _quietUntil) target.Clear();
            else block[..count].CopyTo(target);
            _length += count;
            _lastBlock = Stopwatch.GetTimestamp();
        }
    }

    private async Task MonitorAsync(int rate, CancellationToken token)
    {
        try
        {
            using var live = openSession(rate);
            var samples = new float[_ring.Length];
            using var timer = new PeriodicTimer(TimeSpan.FromMilliseconds(100));
            while (await timer.WaitForNextTickAsync(token).ConfigureAwait(false))
            {
                int count;
                lock (_gate)
                {
                    if (token.IsCancellationRequested) return;
                    count = _length;
                    _ring.AsSpan(0, count).CopyTo(samples);
                    _length = 0;
                    if (count == 0 && Stopwatch.GetElapsedTime(_lastBlock).TotalSeconds > .3)
                        Volatile.Write(ref _frame, Frame with { Current = null });
                }
                if (count == 0) continue;
                live.Append(samples.AsSpan(0, count));
                var frame = live.Update();
                lock (_gate)
                {
                    if (token.IsCancellationRequested) return;
                    if (Stopwatch.GetTimestamp() < _quietUntil) frame = frame with { Current = null };
                    Volatile.Write(ref _frame, frame);
                }
            }
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (Exception ex)
        {
            Debug.WriteLine(ex);
            lock (_gate)
                if (!token.IsCancellationRequested) Volatile.Write(ref _frame, PitchFrame.Empty);
        }
    }

    private void Reset(bool hold, double seconds = 0)
    {
        lock (_gate)
        {
            Volatile.Write(ref _frame, Frame with { Current = null });
            _quietUntil = hold ? long.MaxValue : Stopwatch.GetTimestamp() + (long)(Stopwatch.Frequency * seconds);
        }
    }

    public async Task<bool> PlayAsync(double frequency, ReferenceTone tone)
    {
        Reset(true);
        var id = ++_tone;
        if (output is not IReferencePlayer reference) return false;
        var held = new CancellationTokenSource();
        _held = held;
        var token = held.Token;
        await _outputGate.WaitAsync();
        try
        {
            if (id != _tone) return false;
            await Task.Run(() =>
            {
                if (!token.IsCancellationRequested) reference.StartReference(frequency, tone, token);
            });
            if (id != _tone)
            {
                if (_monitoring) reference.ReleaseReference();
                else reference.EndPractice();
            }
            return id == _tone;
        }
        catch (Exception)
        {
            reference.EndPractice();
            return false;
        }
        finally { _outputGate.Release(); }
    }

    public void Release()
    {
        ++_tone;
        _held?.Cancel();
        _held?.Dispose();
        _held = null;
        (output as IReferencePlayer)?.ReleaseReference();
        // Clear all pre-release samples. Allow the envelope and speaker tail to decay.
        Reset(false, .20);
    }

    public void Stop()
    {
        ++_session;
        Release();
        lock (_gate)
        {
            _stop?.Cancel();
            Volatile.Write(ref _frame, PitchFrame.Empty);
        }
        _stop?.Dispose();
        _stop = null;
        if (_monitoring)
        {
            _monitoring = false;
            input.SamplesCaptured -= Capture;
            input.Cancel();
        }
        (output as IReferencePlayer)?.EndPractice();
    }
    public void Dispose() => Stop();
}
