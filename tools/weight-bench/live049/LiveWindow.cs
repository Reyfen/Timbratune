using System.Diagnostics;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Layout;
using Avalonia.Media;
using Avalonia.Threading;
using SoundFlow.Structs;
using static TimbraTune.WeightLive.Monitor;

namespace TimbraTune.WeightLive;

internal sealed partial class LiveWindow : Window
{
    readonly Engine engine = new();
    readonly CancellationTokenSource closed = new();
    readonly Monitor monitor = new();
    readonly ComboBox inputs = new() { Height = 44, CornerRadius = new(9), HorizontalAlignment = HorizontalAlignment.Stretch };
    readonly Button record = ActionButton("Start microphone", true);
    readonly Button demo = ActionButton("Try demo", false);
    readonly TextBlock status = Text("", 14, Muted);
    readonly TextBlock note = Text("", 12, Muted);
    readonly Grid body = new() { RowDefinitions = new("Auto,*,Auto,Auto,Auto"), RowSpacing = 14 };
    readonly DispatcherTimer timer = new() { Interval = TimeSpan.FromMilliseconds(80) };
    readonly string? check;
    readonly Stopwatch clock = new();
    DeviceInfo[] devices = [];
    Microphones? mics;
    LiveTake? take;
    CancellationTokenSource? halt;
    Task scoring = Task.CompletedTask, feed = Task.CompletedTask;
    double lastSeen, lastAudio, began;
    bool useDemo, closing, allowClose;
    Task starting = Task.CompletedTask, finishing = Task.CompletedTask;
    bool framePending;

    static TextBlock Text(string text, double size, IBrush brush, bool bold = false) => new()
    {
        Text = text,
        FontSize = size,
        Foreground = brush,
        FontWeight = bold ? FontWeight.SemiBold : FontWeight.Normal,
        VerticalAlignment = VerticalAlignment.Center,
        TextTrimming = TextTrimming.CharacterEllipsis
    };
    static Button ActionButton(string text, bool primary) => new()
    {
        Content = text,
        Height = 44,
        Width = primary ? 182 : 118,
        FontSize = 14,
        FontWeight = FontWeight.SemiBold,
        CornerRadius = new(10),
        Background = primary ? Mint : GridLine,
        Foreground = primary ? Base : Ink,
        HorizontalContentAlignment = HorizontalAlignment.Center,
        VerticalContentAlignment = VerticalAlignment.Center
    };

    public LiveWindow(string? directory)
    {
        check = directory;
        Title = "TimbraTune   /   Live vocal weight   ·   0.4.9";
        Width = Program.Sustained ? 690 : 906; Height = Program.Sustained ? 582 : 676; MinWidth = 690; MinHeight = 582;
        Background = Base;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        if (check != null)
        {
            // Automated render probe on an isolated surface. No screen reads or simulated input.
            ShowInTaskbar = false;
            ShowActivated = false;
            WindowStartupLocation = WindowStartupLocation.Manual;
            Position = new PixelPoint(-20000, -20000);
        }
        var header = new Grid { ColumnDefinitions = new("Auto,*,Auto") };
        var brand = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 3, Margin = new(0, 0, 13, 0) };
        foreach (double height in new double[] { 10, 22, 32, 17, 25, 11 })
            brand.Children.Add(new Border { Background = Mint, Height = height, Width = 4, CornerRadius = new(3), VerticalAlignment = VerticalAlignment.Center });
        var title = Text("TimbraTune", 25, Ink, true);
        var badge = Text("VOCAL WEIGHT    /    0.4.9", 13, Purple, true);
        header.Children.Add(brand);
        header.Children.Add(title); Grid.SetColumn(title, 1);
        header.Children.Add(badge); Grid.SetColumn(badge, 2);
        var panel = new Border { Background = Surface, CornerRadius = new(18), Child = monitor };
        var buttons = new Grid { ColumnDefinitions = new("*,Auto,Auto"), ColumnSpacing = 12 };
        inputs.ItemsSource = new[] { "System default microphone" };
        inputs.SelectedIndex = 0;
        buttons.Children.Add(inputs);
        buttons.Children.Add(demo); Grid.SetColumn(demo, 1);
        buttons.Children.Add(record); Grid.SetColumn(record, 2);
        foreach (var control in new Control[] { header, panel, status, buttons, note })
        {
            Grid.SetRow(control, body.Children.Count);
            body.Children.Add(control);
        }
        Content = new Border { Padding = new(25, 21, 25, 17), Background = Base, Child = body };
        record.Click += async (_, _) =>
        {
            if (monitor.Mode == Mode.Live) await Stop();
            else await Start(false);
        };
        demo.Click += async (_, _) => await Start(true);
        Opened += async (_, _) => await (starting = Prepare());
        Closing += ClosingWindow;
        timer.Tick += Tick;
        Set(Mode.Loading, "Preparing the local model…");
    }

    void Set(Mode mode, string text)
    {
        monitor.Mode = mode;
        bool ready = mode is Mode.Ready or Mode.Done;
        record.IsEnabled = (ready && mics != null) || mode == Mode.Live;
        record.Content = mode == Mode.Live ? "Stop and analyze" : mode == Mode.Finishing ? "Analyzing…" : "Start microphone";
        record.Background = mode == Mode.Live ? Peach : Mint;
        inputs.IsEnabled = ready && mics != null;
        demo.IsEnabled = ready;
        status.Foreground = mode == Mode.Failed ? Peach : mode == Mode.Live ? Mint : Ink;
        Message(text);
        note.Text = mode == Mode.Live && useDemo ? "Demo uses recorded speech. Microphone and speakers are off." :
            "Audio stays in memory   ·   No calibration   ·   Up to 3 minutes per take";
        monitor.InvalidateVisual();
    }

    void Message(string text)
    {
        if (status.Text == text) return;
        status.Text = text;
        ToolTip.SetTip(status, text);
    }

    async Task Prepare()
    {
        try
        {
            await Task.Run(async () =>
            {
                using var timeout = CancellationTokenSource.CreateLinkedTokenSource(closed.Token);
                timeout.CancelAfter(TimeSpan.FromSeconds(60));
                await engine.Initialize(timeout.Token);
                var x = LiveTake.Example().AsSpan(Engine.Rate, Engine.Window).ToArray();
                var warm = await engine.Score(Array.ConvertAll(x, v => (double)v), timeout.Token);
                if (warm.Score == null) throw new InvalidDataException("Unable to score the warm-up sample.");
            });
            if (closing) return;
            if (check == null || Program.ListInputs)
            {
                try
                {
                    mics = await Task.Run(() => new Microphones());
                    devices = mics.Inputs;
                    inputs.ItemsSource = new[] { "System default microphone" }.Concat(devices.Select(d => d.Name)).ToArray();
                    inputs.SelectedIndex = 0;
                }
                catch (Exception e)
                {
                    mics?.Dispose(); mics = null;
                    if (check != null) throw;
                    Set(Mode.Ready, "No microphone available. Try the demo or reconnect and reopen. " + e.Message);
                    return;
                }
            }
            Set(Mode.Ready, "Speak naturally for 10 seconds or more. Live weight begins after 2 seconds.");
            if (check != null) _ = CheckRun();
        }
        catch (Exception ex) { Fail(ex); }
    }

    Task Start(bool example)
    {
        if (closing || monitor.Mode is not (Mode.Ready or Mode.Done)) return Task.CompletedTask;
        useDemo = example;
        monitor.Reset(example);
        Set(Mode.Starting, example ? "Preparing demo…" : "Opening microphone…");
        return starting = StartCore();
    }

    async Task StartCore()
    {
        int index = inputs.SelectedIndex;
        try
        {
            var live = take = new LiveTake();
            halt = new CancellationTokenSource();
            var token = halt.Token;
            clock.Restart();
            lastSeen = lastAudio = 0;
            if (useDemo)
            {
                var demoAudio = await Task.Run(() => LiveTake.Example(Program.Sustained));
                feed = Task.Run(() => live.Replay(demoAudio, token));
            }
            else await Task.Run(() => mics!.Start(index > 0 ? devices[index - 1] : null, live));
            scoring = Task.Run(() => live.Stream(engine, token, closed.Token));
            began = clock.Elapsed.TotalSeconds;
            Set(Mode.Live, useDemo ? "Demo running. No microphone or speakers in use." : "Listening…");
            timer.Start();
            Animate();
        }
        catch (Exception e)
        {
            halt?.Dispose(); halt = null; take = null;
            Set(Mode.Ready, "Could not start. Check the selected input and microphone permission. " + e.Message);
            if (check != null) Fail(e);
        }
    }

    void Animate()
    {
        if (framePending || monitor.Mode != Mode.Live) return;
        framePending = true;
        RequestAnimationFrame(_ =>
        {
            framePending = false;
            if (monitor.Mode != Mode.Live || take == null) return;
            if (check != null) Stamp();
            var live = take;
            var t = live.Seconds;
            if (t != lastAudio) { lastSeen = clock.Elapsed.TotalSeconds; lastAudio = t; }
            monitor.Time = t;
            monitor.Level = Math.Max(live.Level(), monitor.Level - 1.6);
            monitor.Stalled = clock.Elapsed.TotalSeconds - lastSeen > 1.2;
            Drain(live);
            monitor.InvalidateVisual();
            Animate();
        });
    }

    void Drain(LiveTake live)
    {
        while (live.Updates.TryDequeue(out var p)) monitor.Add(p);
    }

    async void Tick(object? sender, EventArgs e)
    {
        if (monitor.Mode != Mode.Live || take == null) return;
        if (take.Full || clock.Elapsed.TotalSeconds - began >= 180 || scoring.IsFaulted || (useDemo && feed.IsCompleted))
        {
            await Stop(); return;
        }
        double elapsed = take.Seconds;
        var last = monitor.Points.LastOrDefault();
        if (check != null && clock.Elapsed.TotalSeconds > 55) { await Stop(); return; }
        Message(monitor.Stalled ? "No audio arriving. Check the microphone or stop the take." :
            elapsed < 2 ? "Listening for speech…" :
            elapsed - last.Time > .7 && elapsed > 2.7 ? "Waiting for a fresh estimate…" :
            !last.Weight.HasValue ? "Waiting for voiced speech…" :
            elapsed < 10 ? "Live preview   ·   Keep speaking for a more representative take." :
            "Live weight   ·   Stop to score the whole recording.");
    }

    Task Stop()
    {
        if (monitor.Mode != Mode.Live) return finishing;
        timer.Stop();
        Set(Mode.Finishing, "Calculating 0.4.9 on the entire take…");
        return finishing = FinishCore(take!);
    }

    async Task FinishCore(LiveTake live)
    {
        try
        {
            halt!.Cancel();
            if (!useDemo) await Task.Run(() => mics!.Stop());
            await Task.WhenAll(feed, scoring);
            Drain(live);
            monitor.Time = live.Seconds;
            monitor.InvalidateVisual();
            if (closing) return;
            if (live.Count >= Engine.Window)
                monitor.Final = await Task.Run(() => live.Final(engine, closed.Token));
            if (closing) return;
            Set(Mode.Done, live.Count < Engine.Window ? "Too short to score. Please speak for at least 2 seconds." :
                monitor.Final?.Score == null ? "No clear voiced speech. Check the input level and try again." :
                (useDemo ? "Demo complete" : "Take complete") +
                (live.Seconds < 10 ? "   ·   Short preview under 10 seconds." : "   ·   Dashed line shows whole-take weight."));
        }
        catch (Exception ex) { Fail(ex); }
        finally { halt?.Dispose(); halt = null; if (check == null) take = null; }
    }

    void Fail(Exception ex)
    {
        if (closing) return;
        Set(Mode.Failed, "Analysis stopped. " + ex.GetBaseException().Message);
        try
        {
            string dir = check ?? Path.Combine(Engine.Bench(), "obj", "live049");
            Directory.CreateDirectory(dir);
            File.WriteAllText(Path.Combine(dir, "error.log"), ex.ToString());
        }
        catch { /* The error is also displayed in the window. */ }
        if (check != null) { Environment.ExitCode = 1; Close(); }
    }

    async void ClosingWindow(object? sender, WindowClosingEventArgs e)
    {
        if (allowClose) return;
        e.Cancel = true;
        if (closing) return;
        closing = true;
        timer.Stop();
        halt?.Cancel();
        closed.Cancel();
        await Task.Yield();
        try
        {
            await starting;
            await Stop();
            await Task.Run(() => mics?.Dispose());
        }
        finally
        {
            await Task.Run(engine.Dispose);
            closed.Dispose();
            allowClose = true;
            Close();
        }
    }
}
