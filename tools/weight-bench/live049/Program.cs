using Avalonia;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Styling;
using Avalonia.Themes.Fluent;
using System.Text.Json;
using System.Diagnostics;
namespace TimbraTune.WeightLive;

internal sealed class WeightApp : Application
{
    public override void Initialize()
    {
        RequestedThemeVariant = ThemeVariant.Dark;
        Styles.Add(new FluentTheme());
    }
    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
            desktop.MainWindow = new LiveWindow(Program.Check);
        base.OnFrameworkInitializationCompleted();
    }
}

internal static class Program
{
    internal static string? Check;
    internal static bool Sustained, ListInputs;
    [STAThread]
    public static int Main(string[] args)
    {
        if (args.Length == 2 && args[0] == "--bench") return Benchmark(args[1]).GetAwaiter().GetResult();
        if (args.Length >= 2 && args[0] == "--check")
        {
            Sustained = args.Contains("--sustained");
            ListInputs = args.Contains("--list-inputs");
            Check = Path.GetFullPath(args[1]);
            Directory.CreateDirectory(Check);
        }
        try
        {
            int code = AppBuilder.Configure<WeightApp>().UsePlatformDetect().WithInterFont()
                .StartWithClassicDesktopLifetime([]);
            return Environment.ExitCode != 0 ? Environment.ExitCode : code;
        }
        catch (Exception ex) when (Check != null)
        {
            File.WriteAllText(Path.Combine(Check, "error.log"), ex.ToString());
            return 1;
        }
    }

    private static async Task<int> Benchmark(string input)
    {
        var clock = Stopwatch.StartNew();
        using var engine = new Engine();
        using var stop = new CancellationTokenSource(TimeSpan.FromMinutes(3));
        await engine.Initialize(stop.Token);
        Console.WriteLine($"Ready in {clock.Elapsed.TotalSeconds:F2}s");
        foreach (var file in Directory.GetFiles(input, "*.pcm").Order())
        {
            var bytes = File.ReadAllBytes(file);
            var samples = new double[bytes.Length / 8];
            Buffer.BlockCopy(bytes, 0, samples, 0, bytes.Length);
            var reading = await engine.Score(samples, stop.Token);
            Console.WriteLine(Path.GetFileName(file) + " " + JsonSerializer.Serialize(reading));
        }
        return 0;
    }
}
