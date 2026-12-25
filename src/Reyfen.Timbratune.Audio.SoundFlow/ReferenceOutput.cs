using Reyfen.Timbratune.Core.Audio;
using SoundFlow.Abstracts;
using SoundFlow.Structs;

namespace Reyfen.Timbratune.Audio.SoundFlow;

/// <summary>One isolated pitch at a time. Wavetables are built off the audio callback.</summary>
internal sealed class ReferenceOutput(AudioEngine engine, AudioFormat format) : SoundComponent(engine, format)
{
    private const double Rate = SoundFlowAudio.SampleRate;
    private sealed class Tone(double step, float[] clean, float[] speaker, double rise, double decay)
    {
        public readonly double Step = step, Rise = rise, Decay = decay;
        public readonly float[] Clean = clean, Speaker = speaker;
        public volatile float Mix;
    }
    private volatile Tone? _requested;
    private Tone? _playing;
    private double _phase, _gain, _mix;

    // Interpolate through the middle of the volume range. Reserve the full
    // fitted profile for the last few steps of the media slider.
    internal static float SpeakerMix(double volume) => volume switch
    {
        <= .60 => 0,
        < .80 => (float)(.45 * (volume - .60) / .20),
        < .95 => (float)(.45 + .55 * (volume - .80) / .15),
        >= .95 => 1,
        _ => 0
    };

    public void Hold(double hz, ReferenceTone tone, Func<double>? speakerVolume = null, CancellationToken held = default)
    {
        var (attack, release) = tone switch
        {
            ReferenceTone.Ah or ReferenceTone.Wooo => (28, 95),
            _ => (9, 50)
        };
        var clean = ReferenceWave.For(hz, tone);
        var speaker = speakerVolume == null ? clean : ReferenceWave.For(hz, tone, true);
        var note = new Tone(hz * ReferenceWave.Length / Rate, clean, speaker,
            1000d / (attack * Rate), Math.Exp(-6660d / (release * Rate)))
        {
            Mix = SpeakerMix(speakerVolume?.Invoke() ?? 0)
        };
        if (held.IsCancellationRequested) return;
        _requested = note;
        if (speakerVolume != null && held.CanBeCanceled)
            _ = FollowVolumeAsync(note, speakerVolume, held);
    }

    private async Task FollowVolumeAsync(Tone note, Func<double> read, CancellationToken held)
    {
        try
        {
            while (_requested == note)
            {
                await Task.Delay(250, held).ConfigureAwait(false);
                if (_requested != note || held.IsCancellationRequested) return;
                note.Mix = SpeakerMix(read());
            }
        }
        catch (OperationCanceledException) when (held.IsCancellationRequested) { }
    }
    public void Release() => _requested = null;

    protected override void GenerateAudio(Span<float> buffer, int channels)
    {
        var requested = _requested;
        double target = requested?.Mix ?? _mix;
        for (int i = 0; i < buffer.Length; i += channels)
        {
            if (_playing != requested && _gain < .0013)
            {
                _playing = requested;
                _phase = _gain = 0;
                _mix = target;
            }
            if (_playing == null) { buffer[i..].Clear(); return; }
            _gain = requested == _playing ? Math.Min(1, _gain + _playing.Rise) :
                requested == null ? _gain * _playing.Decay : Math.Max(0, _gain - 1 / (.004 * Rate));
            var index = (int)_phase;
            // A 40 ms ramp across the aligned cycles avoids an abrupt timbre change.
            const double step = 1 / (.04 * Rate);
            _mix += Math.Clamp(target - _mix, -step, step);
            var a = _playing.Clean;
            var b = _playing.Speaker;
            double fraction = _phase - index;
            double original = a[index] + fraction * (a[index+1] - a[index]);
            double boosted = b[index] + fraction * (b[index+1] - b[index]);
            var v = (float)(_gain * (original + _mix * (boosted - original)));
            for (int ch = 0; ch < channels; ch++) buffer[i+ch] = v;
            _phase += _playing.Step;
            if (_phase >= ReferenceWave.Length) _phase -= ReferenceWave.Length;
        }
    }
}
