using System.Collections.Concurrent;
using System.Numerics;
using Reyfen.Timbratune.Core.Audio;

namespace Reyfen.Timbratune.Audio.SoundFlow;

/// <summary>Pitch match presets from the listening preview. All spectra stop at 10.5 kHz.</summary>
internal static class ReferenceWave
{
    internal const int Length = 2048;
    private static readonly ConcurrentDictionary<(int Midi, ReferenceTone Tone, bool Speaker), float[]> Cache = new();
    private static readonly double[] Sin = Enumerable.Range(0, Length).Select(i => Math.Sin(Math.Tau * i / Length)).ToArray();
    private static readonly double[] Mix = [.35, .85, .65, 1.90, 3.00];
    private static readonly double[] Cosine = [0,1,-.3524,.5823,-.1798,-.3798,0,.059,0,-.0325,0,.0037,0,-.0302,0,.0064,-.0126,.1232,.018,.1254,.0038,.0588,-.0064,.0358,-.0135,.0314,0,-.0072,0,-.0899,0,-.0409,0,.0372,0,-.059,0,.0006,0,.0086,0,.0208,0,0,0,.0081,0,.0155,0,.0069];
    private static readonly double[] Sine = [0,0,.0292,.6192,.2898,-.3649,0,-.1821,0,-.0208,0,.0295,0,-.0428,0,.1274,-.0133,-.1441,.0059,.0118,.0166,.0445,.0144,.0917,-.0082,.0441,0,.0277,0,-.0657,0,-.0264,0,-.012,0,-.1238,0,.019,0,.0017,0,.0041,0,0,0,-.002,0,.0051,0,.008];

    internal static float[] For(double hz, ReferenceTone tone, bool speaker = false)
    {
        // The pad layouts select semitones. Keep the actual oscillator frequency independent.
        int midi = (int)Math.Round(69 + 12 * Math.Log2(hz / 440));
        if (midi is < 0 or > 127) throw new ArgumentOutOfRangeException(nameof(hz));
        return Cache.GetOrAdd((midi, tone, speaker), static key => Build(key.Midi, key.Tone, key.Speaker));
    }

    private static float[] Build(int midi, ReferenceTone tone, bool speaker)
    {
        double hz = 440 * Math.Pow(2, (midi - 69) / 12d);
        var spectrum = new Complex[(int)(10500 / hz)];
        for (int i = 0; i < spectrum.Length; i++)
        {
            int h = i + 1;
            if (tone is ReferenceTone.Ah or ReferenceTone.Wooo)
            {
                double f = hz * h;
                double Bump(double center, double width) => Math.Exp(-.5 * Math.Pow((f - center) / width, 2));
                // Rounded /u/ has lower resonances and less energy in the upper harmonics.
                // Keep the fundamental clear even when a harmonic lands on the first peak.
                var amplitude = tone == ReferenceTone.Wooo
                    ? (1 + 2.25 * Bump(310, 80) + 1.65 * Bump(850, 110) + .42 * Bump(2250, 160)) / Math.Pow(h, 1.85)
                    : (1 + 4.1 * Bump(740, 125) + 2.5 * Bump(1210, 145) + 1.9 * Bump(2530, 190)) / Math.Pow(h, 1.55);
                spectrum[i] = new Complex(0, -amplitude);
            }
            else if (h < Cosine.Length)
            {
                int band = h == 1 ? 0 : h < 9 ? 1 + h % 2 : h < 24 ? 3 : 4;
                spectrum[i] = new Complex(Cosine[h], -Sine[h]) * Mix[band];
            }
        }
        if (tone == ReferenceTone.BlendedBuzz) Blend(spectrum, midi);
        if (!speaker) return Render(spectrum);

        ShapeForSpeaker(spectrum, hz, tone);
        var profile = SpeakerProfile.For(tone, midi);
        for (int j = 1; j < spectrum.Length; j++)
        {
            double f = hz * (j + 1);
            double band = Math.Min(1, Math.Min(f / 700, 1100 / f));
            double phase = Math.PI / 8 * profile.Phase * j * (j + 1);
            spectrum[j] *= Complex.FromPolarCoordinates(1 + profile.Boost * band * band, phase);
        }
        if (profile.Drive > 0) Compress(spectrum, profile.Drive);

        var loud = Render(spectrum);
        var aligned = new float[Length + 1];
        for (int i = 0; i <= Length; i++)
            aligned[i] = (float)(profile.Scale * loud[(i + profile.Shift) % Length]);
        return aligned;
    }

    // Small speakers lose much of the fundamental. Reinforce the low mids, then
    // reduce the peak-to-average ratio once per cached cycle, never in the callback.
    private static void ShapeForSpeaker(Complex[] spectrum, double hz, ReferenceTone tone)
    {
        var (boost, drive) = tone switch
        {
            ReferenceTone.Wooo => (2.35, 1.5),
            ReferenceTone.Ah => (1.65, 1.7),
            _ => (1.1, 1.8)
        };
        for (int j = 1; j < spectrum.Length; j++)
        {
            double f = hz * (j + 1);
            double band = Math.Min(1, Math.Min(f / 575, 1100 / f));
            spectrum[j] *= 1 + boost * band * band;
            if (tone == ReferenceTone.Wooo && spectrum[j].Magnitude > .88 * spectrum[0].Magnitude)
                spectrum[j] *= .88 * spectrum[0].Magnitude / spectrum[j].Magnitude;
        }

        Compress(spectrum, drive);
    }

    private static void Compress(Complex[] spectrum, double drive)
    {
        var cycle = Render(spectrum);
        for (int i = 0; i < Length; i++)
            cycle[i] = (float)Math.Tanh(drive * cycle[i]);

        // Project the shaped waveform back onto just the original harmonic
        // frequencies below 10.5 kHz. This also removes any DC offset.
        for (int j = 0; j < spectrum.Length; j++)
        {
            double real = 0, imaginary = 0;
            for (int i = 0; i < Length; i++)
            {
                int k = i * (j + 1);
                real += cycle[i] * Sin[(k + Length / 4) % Length];
                imaginary -= cycle[i] * Sin[k % Length];
            }
            spectrum[j] = new Complex(real, imaginary) * (2d / Length);
        }
    }

    private static float[] Render(Complex[] spectrum)
    {
        // A single cycle with a repeated endpoint for linear interpolation.
        var table = new float[Length + 1];
        for (int i = 0; i < Length; i++)
        {
            double sample = 0;
            for (int j = 0; j < spectrum.Length; j++)
            {
                int k = i * (j + 1);
                sample += spectrum[j].Real * Sin[(k + Length / 4) % Length] - spectrum[j].Imaginary * Sin[k % Length];
            }
            table[i] = (float)sample;
        }
        var peak = table.Max(x => Math.Abs(x));
        for (int i = 0; i < Length; i++) table[i] /= peak;
        table[Length] = table[0];
        return table;
    }

    // Interpolate the measured harmonics between adjacent anchors, then blend
    // normalized spectra. Shortest-arc phase interpolation prevents cancellation.
    private static void Blend(Complex[] spectrum, int midi)
    {
        var low = Anchors.LastOrDefault(a => a.Midi <= midi) ?? Anchors[0];
        var high = Anchors.FirstOrDefault(a => a.Midi >= midi) ?? Anchors[^1];
        double t = low == high ? 0 : (double)(midi - low.Midi) / (high.Midi - low.Midi);
        var measured = new Complex[spectrum.Length];
        for (int i = 0; i < spectrum.Length; i++)
            measured[i] = Interpolate(low.At(i), high.At(i), t);
        static double Norm(Complex[] values) => Math.Sqrt(values.Sum(c => c.Real * c.Real + c.Imaginary * c.Imaginary));
        double fitNorm = Norm(spectrum), refNorm = Norm(measured);
        if (refNorm == 0) return;
        for (int i = 0; i < spectrum.Length; i++)
            spectrum[i] = Interpolate(spectrum[i] / fitNorm, measured[i] / refNorm, .30);
    }

    private static Complex Interpolate(Complex a, Complex b, double t)
    {
        if (a == Complex.Zero) return b * t;
        if (b == Complex.Zero) return a * (1 - t);
        double angle = b.Phase - a.Phase;
        return Complex.FromPolarCoordinates(a.Magnitude * (1 - t) + b.Magnitude * t,
            a.Phase + t * Math.Atan2(Math.Sin(angle), Math.Cos(angle)));
    }

    private sealed record Anchor(int Midi, double[] Amplitudes, double[] Phases)
    {
        public Complex At(int i) => i >= Amplitudes.Length ? Complex.Zero
            : Complex.FromPolarCoordinates(Amplitudes[i], Phases[i]);
    }

    // Noise-gated harmonic amplitudes and phases (radians), starting at the fundamental.
    private static readonly Anchor[] Anchors =
    [
        new(43,
            [0, 0.61515, 1, 0.53636, 0.64744, 0, 0.61112, 0.15702, 0.57278, 0,
             0.89482, 0, 0.46974, 0, 0.09398, 0, 0.11851, 0.01204, 0.13632, 0,
             0.39099, 0.01979, 0.21856, 0, 0.34906, 0, 0.59472, 0, 0.68422, 0,
             0.55404, 0.06391, 0.32754, 0.03907, 0.37445, 0, 0.09386, 0.01024, 0.09078, 0,
             0.07749, 0.01667, 0.05978, 0.0157, 0.02356, 0.02585, 0.12147, 0.01017, 0.07108, 0.00888,
             0.04901, 0, 0, 0.01884, 0.09194, 0.01222, 0.11382, 0.01456, 0.17118, 0,
             0.27148, 0, 0.43228, 0, 0.57419, 0, 0.95979, 0, 0.65359, 0,
             0.33792, 0, 0.05955, 0, 0.11246, 0, 0.03966, 0, 0.03585, 0,
             0.02986, 0, 0.03855, 0, 0.03264, 0, 0.02188, 0, 0.05107, 0,
             0.05436, 0, 0.07127, 0, 0.08139, 0, 0.07854, 0, 0.04694, 0,
             0.02545, 0, 0.0069, 0, 0.00934, 0, 0.02102],
            [0, -2.4725, -0.5611, -1.4874, -1.4203, 0, -0.1091, -1.8299, 3.0983, 0,
             -0.5849, 0, -2.0151, 0, -1.6595, 0, 0.5442, -0.0944, -0.3037, 0,
             -0.3161, -0.6163, -0.041, 0, 0.1462, 0, 0.0906, 0, 1.2004, 0,
             0.975, -1.4556, -0.7388, -2.8644, -2.2066, 0, -2.7939, -0.5555, -1.9938, 0,
             -1.5325, -0.1203, 1.5986, 0.3245, 1.9739, 0.2746, 2.4227, 0.6333, 2.0118, 0.9016,
             -1.6557, 0, 0, 2.2846, -2.3953, 2.8428, -3.1017, 3.0973, -2.6666, 0,
             -1.1526, 0, -0.3698, 0, -0.2827, 0, -0.1038, 0, 1.0298, 0,
             1.9132, 0, -2.9506, 0, -2.6219, 0, -1.5039, 0, -1.7521, 0,
             -2.0032, 0, 0.5388, 0, 1.4373, 0, 1.7374, 0, -2.7251, 0,
             -2.1848, 0, -2.1738, 0, -2.707, 0, 2.517, 0, -2.7021, 0,
             -1.8237, 0, -2.2958, 0, -1.903, 0, -2.8586]),
        new(53,
            [0.25534, 0.30153, 1, 0.17525, 0.497, 0.07757, 0.2093, 0, 0.07937, 0,
             0.17647, 0.01404, 0.13471, 0.01973, 0.23916, 0, 0.26762, 0.02585, 0.12041, 0.02138,
             0.06041, 0.0168, 0.03797, 0.00573, 0.07447, 0, 0.03233, 0, 0.02758, 0,
             0.01514, 0, 0.13186, 0, 0.13183, 0, 0.40886, 0, 0.51069, 0,
             0.06883, 0, 0.02751, 0, 0.03108, 0, 0.01006, 0, 0.00369, 0,
             0.01285, 0, 0.01236, 0, 0.00672, 0, 0.00863, 0, 0.00898],
            [0.5546, 2.0594, 1.8869, -1.286, 2.8275, -2.741, 2.0444, 0, 2.4172, 0,
             -2.7011, -2.3986, -1.0761, -1.0191, 0.0303, 0, 1.7232, 1.7229, 0.1069, 3.1398,
             -0.7042, 1.2142, -2.4442, 2.524, 0.8791, 0, 2.1914, 0, 1.411, 0,
             -1.77, 0, 1.1019, 0, -0.6914, 0, 1.002, 0, -3.0724, 0,
             -0.6005, 0, 1.3353, 0, -2.0192, 0, -0.5434, 0, 0.4451, 0,
             1.7098, 0, 0.7637, 0, 1.929, 0, -0.8211, 0, -0.1181]),
        new(54,
            [0.66793, 1, 0.68901, 0.60505, 0.28914, 0.08647, 0.47008, 0.0308, 0.16325, 0.01963,
             0.36344, 0.02329, 0.44295, 0.01832, 0.49668, 0, 0.50456, 0.07623, 0.25093, 0.02081,
             0.15299, 0.03561, 0.05639, 0.05822, 0.11987, 0.01225, 0.06944, 0.01893, 0.10499, 0.01711,
             0.34526, 0, 0.19673, 0.1136, 0.94045, 0.21559, 0.44695, 0.11316, 0.22009, 0.0264,
             0.0942, 0.01666, 0.05244, 0.01263, 0.0213, 0.0065, 0.01796, 0.0075, 0.0319, 0.01289,
             0.08401, 0.01847, 0.03201, 0, 0.01438],
            [-0.006, -2.6629, -0.7163, -1.8737, 1.6153, -1.613, 0.3142, -2.2701, 1.9444, -1.9383,
             -1.676, -2.4464, 2.7066, -2.4856, 0.1667, 0, -2.752, -3.0208, -1.1217, 2.3484,
             2.5018, 1.6254, 2.0595, 1.2871, 1.0184, -1.2424, -0.1421, -2.3784, -0.6507, 0.8735,
             1.6378, 0, 2.2031, -0.6879, -0.0017, -3.1177, -2.0516, 0.5647, 2.7267, -1.0502,
             1.9104, -1.7636, -0.6495, -2.261, -0.2505, 3.106, -0.7735, 2.7657, -1.4816, 1.4813,
             -2.8694, -1.5562, 0.0051, 0, -2.1926]),
        new(56,
            [0.32837, 0.37748, 1, 0.15208, 0.57871, 0.02009, 0.02629, 0, 0.10068, 0,
             0.13126, 0, 0.20469, 0, 0.26605, 0, 0.13044, 0, 0.01875, 0,
             0.04877, 0, 0.04268, 0, 0.0295, 0, 0.03959, 0, 0.12169, 0,
             0.39233, 0, 0.06319, 0, 0.06626, 0, 0.0388, 0, 0.02038, 0,
             0.01424, 0, 0.01454, 0, 0.0172, 0, 0.01484, 0, 0.00944],
            [1.7807, 2.7206, 2.9418, -1.415, 2.0667, -2.5753, 0.0428, 0, -0.7954, 0,
             -1.7743, 0, -2.3516, 0, 3.0522, 0, -1.3704, 0, -0.4936, 0,
             1.2327, 0, 1.8549, 0, 1.3379, 0, -1.9579, 0, 3.0679, 0,
             1.8438, 0, 2.3719, 0, 2.3429, 0, 2.2637, 0, 3.1406, 0,
             -1.7038, 0, 0.4575, 0, -0.6892, 0, -1.641, 0, -2.4888]),
        new(62,
            [0.4358, 0.31259, 1, 0.5708, 0.03631, 0, 0.20711, 0, 0.33654, 0,
             0.16354, 0.02435, 0.10707, 0.01398, 0.04999, 0.00882, 0.03201, 0, 0.13151, 0.01404,
             0.23968, 0, 0.79301, 0, 0.04299, 0, 0.02553, 0, 0.01358, 0,
             0.03016, 0, 0.01227, 0, 0.0052],
            [-2.1923, 2.0075, -1.0395, 1.4979, -0.7787, 0, -3.1363, 0, 1.0009, 0,
             -2.4558, 2.2639, -0.1593, 0.595, -1.3863, 1.0715, 0.1377, 0, 2.2978, 2.816,
             -2.4847, 0, 1.8828, 0, 1.2287, 0, 0.6211, 0, 0.4487, 0,
             1.3166, 0, -2.2243, 0, -1.0024]),
        new(71,
            [1, 0.24292, 0.02498, 0.06931, 0.12947, 0.0475, 0.12369, 0.02061, 0.08276, 0.00097,
             0.01381, 0.01517, 0.43931, 0.00948, 0.04784, 0.00164, 0.00699, 0, 0.03761, 0,
             0.00408],
            [0.9415, -0.9231, 0.8596, -3.032, 2.9923, -1.8856, -0.7619, 1.0669, -1.2178, -2.274,
             1.1222, 0.725, -2.5953, 2.5568, -0.0536, 0.1872, -2.6918, 0, -0.5817, 0,
             1.8033]),
    ];
}
