using System.Diagnostics;
using System.Globalization;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Media;

namespace TimbraTune.WeightLive;

internal enum Mode { Loading, Ready, Starting, Live, Finishing, Done, Failed }

internal sealed class Monitor : Control
{
    internal static readonly IBrush Ink = Brush.Parse("#F3F4FC"), Muted = Brush.Parse("#ACB3CE"),
        Mint = Brush.Parse("#63E3CD"), Purple = Brush.Parse("#C3B4FF"), Peach = Brush.Parse("#FFAA91"),
        GridLine = Brush.Parse("#343C54"), Surface = Brush.Parse("#1A2136"), Base = Brush.Parse("#101627");
    static readonly Pen GridPen = new(GridLine), AccentPen = new(Mint, 3, lineCap: PenLineCap.Round);
    readonly Dictionary<(string, double, IBrush, bool), FormattedText> texts = new();
    public readonly List<Sample> Points = new();
    public Mode Mode;
    public Reading? Final;
    public double Time, Level = -100;
    public bool Demo;
    public bool Stalled;
    public int Draws { get; private set; }
    long changed;
    double? previous;
    public void Add(Sample p)
    {
        previous = Points.Count > 0 && p.Time - Points[^1].Time < .42 ? Points[^1].Weight : null;
        Points.Add(p);
        changed = Stopwatch.GetTimestamp();
    }

    public void Reset(bool demo)
    {
        Demo = demo;
        Points.Clear();
        Time = 0;
        Level = -100;
        previous = null;
        Stalled = false;
        Final = null;
    }

    FormattedText Caption(string s, double size, IBrush brush, bool bold)
    {
        var key = (s, size, brush, bold);
        if (texts.TryGetValue(key, out var text)) return text;
        if (texts.Count > 400) texts.Clear();
        return texts[key] = new FormattedText(s, CultureInfo.InvariantCulture, FlowDirection.LeftToRight,
            new Typeface(FontFamily.Default, FontStyle.Normal, bold ? FontWeight.SemiBold : FontWeight.Normal), size, brush);
    }

    public override void Render(DrawingContext c)
    {
        Draws++;
        double w = Bounds.Width, h = Bounds.Height;
        if (w < 480 || h < 270) return;
        void Label(string str, double size, double x, double y, IBrush? color = null, bool bold = false, double align = 0)
        {
            var t = Caption(str, size, color ?? Ink, bold);
            c.DrawText(t, new Point(x - align * t.Width, y - t.Height / 2));
        }
        bool done = Mode == Mode.Done;
        bool running = Mode == Mode.Live;
        bool pending = Mode == Mode.Finishing;
        var last = Points.LastOrDefault();
        bool visible = running && !Stalled && Time - last.Time < .65 && last.Weight.HasValue;
        double? score = done ? Final?.Score : visible ? last.Weight : null;
        double? pitch = done ? Final?.Pitch : visible ? last.Pitch : null;

        Label(done ? "Whole take" : pending ? "Analyzing take" : "Live weight", 15, 26, 29, Muted, true);
        Label(score?.ToString("F2") ?? "—", 49, 24, 76, Mint, true);
        Label("Pitch", 15, w * .30, 29, Muted, true);
        Label(pitch.HasValue ? $"{pitch:F0} Hz" : "—", 28, w * .30, 78, Ink, true);
        Label("Duration", 15, w * .53, 29, Muted, true);
        Label(TimeSpan.FromSeconds(Time).ToString(@"mm\:ss"), 28, w * .53, 78, Ink, true);
        double meter = w * .754, width = w - 26 - meter;
        Label(done ? "Live window" : "Input level", 15, meter, 29, Muted, true);
        if (done) Label("2 seconds", 20, meter, 78, Ink, true);
        else
        {
            for (int j = 0; j < 20; j++)
            {
                var shade = running && Level > -60 + j * 3 ? (j > 17 ? Peach : Mint) : GridLine;
                c.DrawRectangle(shade, null, new Rect(meter + j * width / 20, 61, width / 20 - 2, 14), 2, 2);
            }
            Label(!running ? "Idle" : Stalled ? "No input" : Level < -70 ? "Quiet" : Level > -.3 ? "Near clipping" : $"{Level:F0} dBFS",
                  12, meter, 93, Level > -.3 && running ? Peach : Muted);
        }

        c.DrawLine(GridPen, new(24, 118), new(w - 24, 118));
        Label("Weight over time", 16, 26, 146, Ink, true);
        Label(done || pending ? "Two-second windows" : Demo ? "Demo  /  recorded speech" : "Two-second window", 13, w - 26, 146, Muted, false, 1);

        double left = 84, right = w - 30, top = 185, bottom = h - 42;
        double span = done || pending ? Math.Max(5, Time) : 20;
        double start = Math.Max(0, Time - span);
        double X(double t) => left + (t - start) / span * (right - left);
        double Y(double v) => bottom - (v - 1) / 6 * (bottom - top);
        for (int i = 1; i <= 7; i++)
        {
            c.DrawLine(GridPen, new(left, Y(i)), new(right, Y(i)));
            if (i is 1 or 4 or 7)
            {
                Label(i.ToString(), 13, left - 12, Y(i), Ink, true, 1);
                Label(i == 1 ? "Light" : i == 7 ? "Heavy" : "Mid", 12, left - 30, Y(i), Muted, false, 1);
            }
        }
        double step = span <= 6 ? 1 : span <= 24 ? 4 : span <= 40 ? 8 : span <= 75 ? 15 : 30;
        for (double i = Math.Ceiling(start / step) * step; i <= start + span + .001; i += step)
        {
            double x = X(i);
            c.DrawLine(GridPen, new(x, top), new(x, bottom));
            Label(i.ToString("0") + "s", 12, x, bottom + 20, Muted, false, .5);
        }
        if (done && score is double mean)
        {
            c.DrawLine(new Pen(Purple, 1.5, DashStyle.Dash), new(left, Y(mean)), new(right, Y(mean)));
        }

        if (!Points.Any(p => p.Weight.HasValue))
        {
            string hint = running ? (Time < 2 ? "Listening for two seconds…" : "Waiting for voiced speech") :
                pending ? "Checking the whole take…" : done ? "No usable speech" :
                Mode == Mode.Loading ? "Loading the 0.4.9 model…" : "Start the microphone or try the demo";
            var txt = Caption(hint, 15, Muted, false);
            var rect = new Rect((left + right - txt.Width) / 2 - 12, Y(4) - 16, txt.Width + 24, 32);
            c.DrawRectangle(Surface, null, rect, 10, 10);
            Label(hint, 15, (left + right) / 2, Y(4), Muted, false, .5);
            return;
        }

        using (c.PushClip(new Rect(left - 5, top - 6, right - left + 11, bottom - top + 12)))
        {
            Point? prior = null;
            double priorTime = 0;
            for (int i = 0; i < Points.Count; i++)
            {
                var value = Points[i];
                if (value.Time < start - .5 || value.Weight is not double y) { prior = null; continue; }
                double t = value.Time;
                if (i == Points.Count - 1 && visible && previous is double a)
                {
                    double u = Math.Min(1, Stopwatch.GetElapsedTime(changed).TotalSeconds / .13);
                    double k = u * u * (3 - 2 * u);
                    t = Points[i - 1].Time + (t - Points[i - 1].Time) * k;
                    y = a + (y - a) * k;
                }
                Point next = new(X(t), Y(y));
                if (prior is Point p && t - priorTime < .42) c.DrawLine(AccentPen, p, next);
                else c.DrawEllipse(Mint, null, next, 1.7, 1.7);
                prior = next;
                priorTime = t;
            }
            if (visible && prior is Point end) c.DrawEllipse(Mint, new Pen(Surface, 2), end, 5, 5);
        }
    }
}
