using System.IO.Pipes;
using System.Security.Cryptography;
using System.Text;
using Reyfen.Timbratune.Core.Diagnostics;
using Reyfen.Timbratune.Shared.Platform;

namespace Reyfen.Timbratune.Desktop;

/// <summary>One UI owner per user/data folder. Command-line analysis bypasses this channel.</summary>
internal sealed class DesktopDocuments(DocumentInbox inbox, IAppLog log) : IDisposable
{
    private readonly CancellationTokenSource _stop = new();
    private Mutex? _owner;
    private readonly string _name = "Timbratune-" + Convert.ToHexString(SHA256.HashData(
        Encoding.UTF8.GetBytes(Environment.UserName + "\n" +
            (Environment.GetEnvironmentVariable("TIMBRATUNE_DATA_DIR") ??
                Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData)))))[..24];

    public bool Start(string[] args)
    {
        var paths = args.Where(p => p.EndsWith(".tmbr", StringComparison.OrdinalIgnoreCase))
            .Select(Path.GetFullPath).ToArray();
        _owner = new Mutex(true, _name, out var first);
        if (!first)
        {
            _owner.Dispose();
            _owner = null;
            if (paths.Length == 0) return false;
            foreach (var path in paths)
            {
                try
                {
                    using var pipe = new NamedPipeClientStream(".", _name, PipeDirection.InOut,
                        PipeOptions.CurrentUserOnly | PipeOptions.Asynchronous);
                    pipe.Connect(2000);
                    using var limit = new CancellationTokenSource(TimeSpan.FromSeconds(4));
                    Send(pipe, path, limit.Token).GetAwaiter().GetResult();
                }
                catch (Exception ex) when (ex is IOException or TimeoutException or OperationCanceledException)
                {
                    // Let the user open a failed handoff in this process.
                    Queue(path);
                    first = true;
                }
            }
            return !first;
        }
        foreach (var path in paths) Queue(path);
        var token = _stop.Token;
        _ = Task.Run(() => DocumentPipeLoop.RunAsync(AcceptAsync, log, token));
        return false;
    }

    private static async Task Send(Stream pipe, string path, CancellationToken token)
    {
        var bytes = Encoding.UTF8.GetBytes(path);
        await pipe.WriteAsync(BitConverter.GetBytes(bytes.Length), token).ConfigureAwait(false);
        await pipe.WriteAsync(bytes, token).ConfigureAwait(false);
        await pipe.ReadExactlyAsync(new byte[1], token).ConfigureAwait(false);
    }

    private async Task AcceptAsync(CancellationToken token)
    {
        using var server = new NamedPipeServerStream(_name, PipeDirection.InOut, 1,
            PipeTransmissionMode.Byte, PipeOptions.Asynchronous | PipeOptions.CurrentUserOnly);
        await server.WaitForConnectionAsync(token);
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
        timeout.CancelAfter(TimeSpan.FromSeconds(3));
        var path = await DocumentMessage.ReadPathAsync(server, timeout.Token);
        if (path == null) return;
        Queue(path);
        await server.WriteAsync(new byte[] { 1 }, timeout.Token);
    }

    private void Queue(string path)
    {
        if (!Path.IsPathFullyQualified(path) || path.Contains('\0') ||
            !path.EndsWith(".tmbr", StringComparison.OrdinalIgnoreCase)) return;
        inbox.Open(new PickedFile(Path.GetFileName(path), () => Task.Run<Stream>(() => File.OpenRead(path))));
    }

    public void Dispose()
    {
        _stop.Cancel();
        _owner?.Dispose();
    }
}
