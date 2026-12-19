using System.Reflection;
using Reyfen.Timbratune.Core.Analysis;
using TimbraTune.WeightLive;

namespace Reyfen.Timbratune.Desktop;

/// <summary>One isolated worker for desktop sessions. Only a build with the specific local
/// research checkout enabled can start it. The audio library and phones have no process dependency.</summary>
internal sealed class DesktopWeight : IWeightEstimator, IDisposable
{
    internal static string? BenchRoot => typeof(DesktopWeight).Assembly
        .GetCustomAttributes<AssemblyMetadataAttribute>().FirstOrDefault(a => a.Key == "TimbraTune.WeightBench")?.Value;

    private readonly Engine _worker;
    private readonly SemaphoreSlim _gate = new(1, 1);
    private readonly CancellationTokenSource _lifetime = new();
    private readonly Task _ready;
    private volatile bool _unavailable;

    public DesktopWeight(string bench)
    {
        _worker = new Engine(bench);
        _ready = Task.Run(async () =>
        {
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(_lifetime.Token);
            timeout.CancelAfter(TimeSpan.FromSeconds(60));
            try
            {
                await _worker.Initialize(timeout.Token);
            }
            catch (Exception ex)
            {
                Disable(ex);
            }
        });
    }

    private void Disable(Exception ex)
    {
        _unavailable = true;
        System.Diagnostics.Trace.TraceWarning("0.4.9 weight is unavailable. {0}", ex.Message);
        Console.Error.WriteLine($"0.4.9 weight unavailable. {ex.GetType().Name} {ex.Message}");
    }

    public async Task<WeightReading> EstimateAsync(double[] mono44100, CancellationToken token)
    {
        await _ready.WaitAsync(token).ConfigureAwait(false);
        await _gate.WaitAsync(token).ConfigureAwait(false);
        try
        {
            if (_unavailable) return new(null, null, Unavailable: true);
            token.ThrowIfCancellationRequested();
            // Always finish an in-flight packet, even if an import is cancelled. Only process
            // exit may interrupt the pipe, or the next window could read the previous reply.
            var result = await Task.Run(() => _worker.Score(mono44100, _lifetime.Token)).ConfigureAwait(false);
            token.ThrowIfCancellationRequested();
            return new(result.Score, result.Pitch, result.Age);
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { throw; }
        catch (Exception ex)
        {
            Disable(ex);
            return new(null, null, Unavailable: true);
        }
        finally { _gate.Release(); }
    }

    public void Dispose()
    {
        _unavailable = true;
        _lifetime.Cancel();
        _ready.GetAwaiter().GetResult();
        _gate.Wait();
        try { _worker.Dispose(); }
        finally { _gate.Release(); _lifetime.Dispose(); }
    }
}
