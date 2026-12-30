using Reyfen.Timbratune.Core.Diagnostics;

namespace Reyfen.Timbratune.Desktop;

internal static class DocumentPipeLoop
{
    internal static async Task RunAsync(Func<CancellationToken, Task> accept, IAppLog log, CancellationToken stop)
    {
        while (!stop.IsCancellationRequested)
        {
            try { await accept(stop); }
            catch (OperationCanceledException) { } // Connection timed out or the owner stopped.
            catch (Exception ex)
            {
                if (ex is not IOException)
                    log.Log(AppLogLevel.Error, "import", ex, "Document pipe failed");
                if (!stop.IsCancellationRequested) await Task.Delay(100);
            }
        }
    }
}
