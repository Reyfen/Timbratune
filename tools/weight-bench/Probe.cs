using System.Globalization;
using Reyfen.Timbratune.Acoustics;
using Reyfen.Timbratune.Core.Analysis.Tracks;
using Reyfen.Timbratune.Core.Analysis.Metrics.Weight;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
foreach (var file in Directory.GetFiles(args[0], "*.pcm").Order())
{
    var bytes = File.ReadAllBytes(file);
    var samples = new double[bytes.Length / sizeof(double)];
    Buffer.BlockCopy(bytes, 0, samples, 0, bytes.Length);
    var track = SavedTrackProvider.Measure(new Sound(samples, 44100), TrackSet.WeightFrames);
    using var output = File.CreateText(Path.Combine(args[1], Path.GetFileNameWithoutExtension(file) + ".csv"));
    output.WriteLine("time,f0,f1,f2,f3,b1,b2,b3,h1,a3,k3,legacy");
    foreach (var w in track.Derived.WeightFrames)
        output.WriteLine($"{w.T},{w.F0},{w.F1},{w.F2},{w.F3},{w.B1},{w.B2},{w.B3},{w.H1},{w.A3},{w.K3},{WeightModule.CorrectedH1A3(w, 44100)}");
}
