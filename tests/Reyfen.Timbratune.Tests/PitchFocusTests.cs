using System.Diagnostics;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Headless;
using Microsoft.Extensions.DependencyInjection;
using Reyfen.Timbratune.App;
using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Shared;
using Reyfen.Timbratune.Shared.Navigation;
using Reyfen.Timbratune.Shared.Platform;
using Reyfen.Timbratune.Shell;

namespace Reyfen.Timbratune.Tests;

/// <summary>Pitch match in the real desktop window, with a steady 150 Hz tone as the microphone.</summary>
[Collection("Headless Avalonia")]
public sealed class PitchFocusTests
{
    private static readonly string Folder = Path.Combine(Path.GetTempPath(), "timbratune-focus-" + Guid.NewGuid().ToString("N"));
    private static ServiceProvider _services = null!;
    private static ToneRecorder _microphone = null!;

    public static AppBuilder BuildAvaloniaApp()
    {
        _microphone = new ToneRecorder();
        var services = new ServiceCollection();
        services.AddTimbratune();
        services.AddSingleton(new DataPaths(Folder));
        services.AddSingleton<IPlatformInfo>(new PlatformInfo());
        services.AddSingleton<IAudioRecorder>(_microphone);
        services.AddSingleton<IAudioPlayer, CompositionTests.NoPlayer>();
        _services = services.BuildServiceProvider();
        return AppBuilder.Configure(() => new TimbratuneApp(_services)).UseSkia()
            .UseHeadless(new AvaloniaHeadlessPlatformOptions { UseHeadlessDrawing = false }).WithInterFont();
    }

    [Fact]
    public async Task PitchMatchListensWhileTheWindowIsOutOfFocus()
    {
        using var session = HeadlessUnitTestSession.StartNew(typeof(PitchFocusTests));
        try
        {
            await session.Dispatch(async () =>
            {
                var vm = _services.GetRequiredService<ShellViewModel>();
                var window = new MainWindow { DataContext = vm };
                window.Show();
                vm.Navigation.Visit(Destination.Pitch);
                await Until(() => vm.Pitch.ShowDot);
                Assert.Equal(1, _microphone.Opened);

                vm.Pitch.Hold(vm.Pitch.Target);
                Assert.True(vm.Pitch.Held);
                Focus(window, false);
                Assert.False(vm.Pitch.Held); // its key release would go to the other window
                Assert.True(vm.Pitch.Active);
                var left = vm.Pitch.Time;
                await Until(() => vm.Pitch.ShowDot && vm.Pitch.Time > left + 1.5);
                Assert.InRange(double.Parse(vm.Pitch.Frequency), 147, 153);

                var trace = vm.Pitch.Trace.Count;
                Focus(window, true);
                Assert.Equal(1, _microphone.Opened); // the same session, its line kept
                Assert.True(trace > 0 && vm.Pitch.Trace.Count >= trace);

                // A microphone that failed while away is opened again on return, as before.
                Focus(window, false);
                _microphone.Silent = true;
                await Task.Delay(1300);
                Focus(window, true); // still silent: one block before this and the microphone counts as working
                Assert.Equal(2, _microphone.Opened);
                _microphone.Silent = false;
                await Until(() => vm.Pitch.ShowDot);

                // Leaving the page still closes the microphone.
                Focus(window, false);
                vm.Navigation.Visit(Destination.Analysis);
                Assert.False(_microphone.IsRecording);
                window.Close();
                return true; // Dispatch only awaits a task with a result
            }, CancellationToken.None);
        }
        finally
        {
            _microphone.Dispose();
            if (Directory.Exists(Folder)) Directory.Delete(Folder, true);
        }
    }

    // The headless platform never reports focus moving to another program.
    private static void Focus(Window window, bool gained)
    {
        var platform = window.PlatformImpl!;
        ((Action?)platform.GetType().GetProperty(gained ? "Activated" : "Deactivated")!.GetValue(platform))!.Invoke();
        Assert.Equal(gained, window.IsActive);
    }

    private static async Task Until(Func<bool> done)
    {
        var clock = Stopwatch.StartNew();
        while (!done())
        {
            Assert.True(clock.Elapsed.TotalSeconds < 15, "Timed out waiting for the pitch line.");
            await Task.Delay(20);
        }
    }

    private sealed class ToneRecorder : IAudioRecorder
    {
        private Timer? _timer;
        private long _sent;
        private readonly Stopwatch _clock = new();
        public int Opened { get; private set; }
        public volatile bool Silent;
        public bool IsRecording => _timer != null;
        public int SampleRate => 44100;
        public event SamplesCapturedHandler? SamplesCaptured;
        public void Start()
        {
            Opened++;
            _sent = 0;
            _clock.Restart();
            _timer = new Timer(_ => Send(), null, 20, 20);
        }
        private void Send()
        {
            lock (_clock)
            {
                var due = (long)(_clock.Elapsed.TotalSeconds * SampleRate) - _sent;
                if (due <= 0) return;
                var block = new float[due];
                for (var i = 0; i < due; i++)
                    for (var h = 1; h <= 8; h++)
                        block[i] += (float)(.2 / h * Math.Sin(2 * Math.PI * 150 * h * (_sent + i) / SampleRate));
                _sent += due;
                if (!Silent) SamplesCaptured?.Invoke(block);
            }
        }
        public Task<string> StopAsync() => throw new NotSupportedException();
        public void Cancel() { _timer?.Dispose(); _timer = null; }
        public void Dispose() => Cancel();
    }
}
