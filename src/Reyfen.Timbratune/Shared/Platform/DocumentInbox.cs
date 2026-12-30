using Avalonia.Threading;
using Reyfen.Timbratune.Core.Diagnostics;

namespace Reyfen.Timbratune.Shared.Platform;

/// <summary>OS opens can arrive on the pipe thread, including before Avalonia starts.</summary>
public sealed class DocumentInbox(IAppLog log)
{
    private readonly object _gate = new();
    private readonly Queue<PickedFile> _pending = new();
    private Func<PickedFile, Task>? _import;
    private Func<bool>? _busy;
    private bool _reading;

    // Resolve the dispatcher only when the UI is ready. Tests supply a manual event loop.
    internal Action<Func<Task>> Post { get; init; } =
        work => Dispatcher.UIThread.Post(() => _ = work());

    public void Open(PickedFile file)
    {
        if (!file.Name.EndsWith(".tmbr", StringComparison.OrdinalIgnoreCase)) return;
        lock (_gate)
        {
            _pending.Enqueue(file);
            if (_import == null) return;
        }
        Post(DrainAsync);
    }

    public void Attach(Func<bool> busy, Func<PickedFile, Task> import)
    {
        lock (_gate)
        {
            _busy = busy;
            _import = import;
        }
        Resume();
    }

    public void Resume()
    {
        lock (_gate)
            if (_import == null || _pending.Count == 0) return;
        Post(DrainAsync);
    }

    // Only the UI runs the drain. An unlock notification may arrive while awaiting an import.
    private async Task DrainAsync()
    {
        if (_reading || _busy == null || _import == null) return;
        _reading = true;
        try
        {
            while (!_busy())
            {
                PickedFile file;
                lock (_gate)
                {
                    if (_pending.Count == 0) break;
                    file = _pending.Dequeue();
                }
                try { await _import(file); }
                catch (Exception ex) { log.Log(AppLogLevel.Error, "import", ex, "Document import failed"); }
            }
        }
        catch (Exception ex) { log.Log(AppLogLevel.Error, "import", ex, "Could not resume document imports"); }
        finally { _reading = false; }
    }
}
