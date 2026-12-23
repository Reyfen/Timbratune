using Reyfen.Timbratune.Acoustics;
using Reyfen.Timbratune.Acoustics.Formants;

namespace Reyfen.Timbratune.Core.Audio.Decoding;

/// <summary>
/// The one place decoded audio is converted for analysis: mixed down to mono and brought to
/// 44.1 kHz, written as a PCM16 WAV. Audio already at 44.1 kHz streams straight to the file
/// (mono untouched, other channel counts averaged). Other rates use overlapping blocks so resampling
/// never requires a second, full-length copy of the input.
/// </summary>
public sealed class AnalysisWavSink : IPcmSink, IDisposable
{
    /// <summary>The rate takes are stored at (what analyze.py converted everything to).</summary>
    public const int SampleRate = 44100;

    private const int ChunkFrames = 1 << 16;

    private readonly WavWriter _writer;
    private int _rate, _channels;
    private float[]? _mix;                           // a downmixed block
    private float[]? _pending;
    private int _used, _guard;
    private bool _completed;

    public AnalysisWavSink(Stream target, bool leaveOpen = false) => _writer = new WavWriter(target, SampleRate, 1, leaveOpen);

    /// <summary>Frames written to the WAV so far (all of them after <see cref="Complete"/>).</summary>
    public long Frames { get; private set; }

    /// <summary>Frames received from the decoder, at its own rate.</summary>
    public long SourceFrames { get; private set; }

    public void SetFormat(int sampleRate, int channels)
    {
        if (_rate != 0) throw new InvalidOperationException("The format was already set.");
        if (sampleRate <= 0 || channels <= 0) throw new InvalidDataException($"Not a usable audio format ({sampleRate} Hz, {channels} channels).");
        _rate = sampleRate;
        _channels = channels;
        if (sampleRate > 384000) throw new InvalidDataException("Unsupported sampling frequency.");
        if (sampleRate != SampleRate) _pending = new float[3 * sampleRate];
    }

    public void Write(ReadOnlySpan<float> interleaved)
    {
        if (_rate == 0) throw new InvalidOperationException("SetFormat comes before the samples.");
        if (_completed) throw new InvalidOperationException("Already completed.");
        var frames = interleaved.Length / _channels;
        SourceFrames += frames;
        if (_pending is null)
        {
            if (_channels == 1) _writer.Write(interleaved);
            else
                for (var f = 0; f < frames; f += ChunkFrames)
                {
                    var n = Math.Min(ChunkFrames, frames - f);
                    _writer.Write(Downmix(interleaved.Slice(f * _channels, n * _channels), n));
                }
            Frames += frames;
            return;
        }
        for (var f = 0; f < frames;)
        {
            int n = Math.Min(ChunkFrames, Math.Min(_pending.Length - _used, frames - f));
            var block = interleaved.Slice(f * _channels, n * _channels);
            (_channels == 1 ? block : Downmix(block, n)).CopyTo(_pending.AsSpan(_used));
            _used += n;
            f += n;
            if (_used == _pending.Length) FlushBlock(last: false);
        }
    }

    public void Complete()
    {
        if (_completed) return;
        _completed = true;
        if (SourceFrames == 0) throw new InvalidDataException("No audio could be decoded.");
        if (_pending != null) FlushBlock(last: true);
    }

    // Write only whole seconds until EOF, so the two sample clocks never drift.
    // Keep a second of context on each side of the next seam.
    private void FlushBlock(bool last)
    {
        var mono = new double[_used];
        for (int i = 0; i < _used; i++) mono[i] = _pending![i];
        var samples = Resampler.Resample(new Sound(mono, _rate), SampleRate).Channel(0);
        int start = _guard * SampleRate, stop = last ? samples.Length : 2 * SampleRate;
        var block = new float[ChunkFrames];
        for (int f = start; f < stop; f += ChunkFrames)
        {
            int n = Math.Min(ChunkFrames, stop - f);
            for (int i = 0; i < n; i++) block[i] = (float)samples[f + i];
            _writer.Write(block.AsSpan(0, n));
            Frames += n;
        }
        if (!last)
        {
            _guard = 1;
            _used -= _rate;
            _pending!.AsSpan(_rate, _used).CopyTo(_pending);
        }
    }

    /// <summary>Closes the WAV (its header then says how much was written).</summary>
    public void Dispose() => _writer.Dispose();

    private ReadOnlySpan<float> Downmix(ReadOnlySpan<float> interleaved, int frames)
    {
        _mix ??= new float[ChunkFrames];
        var scale = 1f / _channels;
        for (var f = 0; f < frames; f++)
        {
            var sum = 0f;
            var frame = interleaved.Slice(f * _channels, _channels);
            foreach (var s in frame) sum += s;
            _mix[f] = sum * scale;
        }
        return _mix.AsSpan(0, frames);
    }
}
