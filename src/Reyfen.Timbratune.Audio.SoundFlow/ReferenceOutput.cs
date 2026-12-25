using SoundFlow.Abstracts;
using SoundFlow.Structs;

namespace Reyfen.Timbratune.Audio.SoundFlow;

/// <summary>Replays the owner's single-note reference from Practice.html. No audio files or recording.</summary>
internal sealed class ReferenceOutput(AudioEngine engine, AudioFormat format) : SoundComponent(engine, format)
{
    private static readonly double[] Cosine = [0,1,-.3524,.5823,-.1798,-.3798,0,.059,0,-.0325,0,.0037,0,-.0302,0,.0064,-.0126,.1232,.018,.1254,.0038,.0588,-.0064,.0358,-.0135,.0314,0,-.0072,0,-.0899,0,-.0409,0,.0372,0,-.059,0,.0006,0,.0086,0,.0208,0,0,0,.0081,0,.0155,0,.0069];
    private static readonly double[] Sine = [0,0,.0292,.6192,.2898,-.3649,0,-.1821,0,-.0208,0,.0295,0,-.0428,0,.1274,-.0133,-.1441,.0059,.0118,.0166,.0445,.0144,.0917,-.0082,.0441,0,.0277,0,-.0657,0,-.0264,0,-.012,0,-.1238,0,.019,0,.0017,0,.0041,0,0,0,-.002,0,.0051,0,.008];
    private const int Length = 2048;
    private const double Rate = SoundFlowAudio.SampleRate;
    private sealed record Tone(double Step, float[] Table);
    private static readonly System.Collections.Concurrent.ConcurrentDictionary<int, float[]> Tables = new();
    private volatile Tone? _requested;
    private Tone? _playing;
    private double _phase, _gain;

    public void Hold(double hz)
    {
        var count = Math.Min(Cosine.Length, 1 + (int)(Math.Min(10500, Rate * .46) / hz));
        _requested = new Tone(hz * Length / Rate, Tables.GetOrAdd(count, MakeTable));
    }
    public void Release() => _requested = null;

    private static float[] MakeTable(int count)
    {
        var table = new float[Length + 1];
        for (var i = 0; i < Length; i++)
        {
            double sample = 0;
            for (var j = 1; j < count; j++)
            {
                var angle = 2 * Math.PI * i * j / Length;
                sample += Cosine[j] * Math.Cos(angle) + Sine[j] * Math.Sin(angle);
            }
            table[i] = (float)sample;
        }
        // Normalize each band-limited table to full scale. Linear interpolation and
        // the attack/release envelope stay within that peak. The OS controls volume.
        var peak = table.Max(x => Math.Abs(x));
        for (var i = 0; i < Length; i++) table[i] /= peak;
        table[Length] = table[0];
        return table;
    }

    protected override void GenerateAudio(Span<float> buffer, int channels)
    {
        var requested = _requested;
        var decay = Math.Exp(-1 / (.009 * Rate));
        for (int i = 0; i < buffer.Length; i += channels)
        {
            if (_playing != requested && _gain < .0013)
            {
                _playing = requested;
                _phase = _gain = 0;
            }
            if (_playing == null) { buffer[i..].Clear(); return; }
            _gain = requested == _playing ? Math.Min(1, _gain + 1 / (.012 * Rate)) :
                requested == null ? _gain * decay : Math.Max(0, _gain - 1 / (.004 * Rate));
            var index = (int)_phase;
            var t = _playing.Table;
            var v = (float)(_gain * (t[index] + (_phase-index) * (t[index+1]-t[index])));
            for (int ch = 0; ch < channels; ch++) buffer[i+ch] = v;
            _phase += _playing.Step;
            if (_phase >= Length) _phase -= Length;
        }
    }
}
