using Reyfen.Timbratune.Core.Audio;
using SoundFlow.Abstracts;
using SoundFlow.Structs;

namespace Reyfen.Timbratune.Audio.SoundFlow;

/// <summary>One isolated pitch at a time. Wavetables are built off the audio callback.</summary>
internal sealed class ReferenceOutput(AudioEngine engine, AudioFormat format) : SoundComponent(engine, format)
{
    private const double Rate = SoundFlowAudio.SampleRate;
    private sealed record Tone(double Step, float[] Table, double Rise, double Decay);
    private volatile Tone? _requested;
    private Tone? _playing;
    private double _phase, _gain;

    public void Hold(double hz, ReferenceTone tone, bool speaker = false)
    {
        var (attack, release) = tone switch
        {
            ReferenceTone.Ah or ReferenceTone.Wooo => (28, 95),
            _ => (9, 50)
        };
        _requested = new Tone(hz * ReferenceWave.Length / Rate, ReferenceWave.For(hz, tone, speaker),
            1000d / (attack * Rate), Math.Exp(-6660d / (release * Rate)));
    }
    public void Release() => _requested = null;

    protected override void GenerateAudio(Span<float> buffer, int channels)
    {
        var requested = _requested;
        for (int i = 0; i < buffer.Length; i += channels)
        {
            if (_playing != requested && _gain < .0013)
            {
                _playing = requested;
                _phase = _gain = 0;
            }
            if (_playing == null) { buffer[i..].Clear(); return; }
            _gain = requested == _playing ? Math.Min(1, _gain + _playing.Rise) :
                requested == null ? _gain * _playing.Decay : Math.Max(0, _gain - 1 / (.004 * Rate));
            var index = (int)_phase;
            var t = _playing.Table;
            var v = (float)(_gain * (t[index] + (_phase-index) * (t[index+1]-t[index])));
            for (int ch = 0; ch < channels; ch++) buffer[i+ch] = v;
            _phase += _playing.Step;
            if (_phase >= ReferenceWave.Length) _phase -= ReferenceWave.Length;
        }
    }
}
