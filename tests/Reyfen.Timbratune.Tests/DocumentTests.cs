using System.Diagnostics;
using System.Text;
using Reyfen.Timbratune.App;
using Reyfen.Timbratune.Core.Diagnostics;
using Reyfen.Timbratune.Desktop;
using Reyfen.Timbratune.Shared.Navigation;
using Reyfen.Timbratune.Shared.Platform;

namespace Reyfen.Timbratune.Tests;

public sealed class DocumentTests
{
    private static PickedFile File(string name) => new(name, () => throw new InvalidOperationException());

    private sealed class TestLog : IAppLog
    {
        public List<Exception?> Errors { get; } = [];
        public bool IsEnabled(AppLogLevel level) => true;
        public void Write(AppLogLevel level, string area, string message, Exception? error = null) =>
            Errors.Add(error);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task WaitingFileOpensAsSoonAsNavigationOrOverlayAllows(bool locked)
    {
        var posts = new Queue<Func<Task>>();
        var inbox = new DocumentInbox(NullAppLog.Instance) { Post = posts.Enqueue };
        var overlays = new OverlayHost();
        var navigation = new PracticeNavigation(overlays) { Page = Destination.Read };
        var opened = new List<(string, Destination)>();
        await TimbratuneApp.StartDocumentsAsync(() => Task.CompletedTask, inbox, navigation, overlays,
            file => { opened.Add((file.Name, navigation.Page)); return Task.CompletedTask; }, NullAppLog.Instance);

        if (locked) navigation.Locked = true;
        else overlays.Push(new object());
        inbox.Open(File("waiting.tmbr"));
        while (posts.TryDequeue(out var work)) await work();
        Assert.Empty(opened);
        Assert.Equal(Destination.Read, navigation.Page);

        if (locked) navigation.Locked = false;
        else Assert.True(overlays.CloseTop());
        while (posts.TryDequeue(out var resumed)) await resumed();
        Assert.Equal(("waiting.tmbr", Destination.Analysis), Assert.Single(opened));
    }

    [Fact]
    public async Task FailedStartupLogsAndStillOpensQueuedFile()
    {
        var log = new TestLog();
        var posts = new Queue<Func<Task>>();
        var inbox = new DocumentInbox(log) { Post = posts.Enqueue };
        var overlays = new OverlayHost();
        var startup = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var failure = new InvalidOperationException();
        string? opened = null;
        var ready = TimbratuneApp.StartDocumentsAsync(() => startup.Task, inbox, new PracticeNavigation(overlays),
            overlays, file => { opened = file.Name; return Task.CompletedTask; }, log);
        inbox.Open(File("early.tmbr"));
        Assert.Empty(posts);
        startup.SetException(failure);
        await ready;
        while (posts.TryDequeue(out var work)) await work();
        Assert.Equal("early.tmbr", opened);
        Assert.Same(failure, Assert.Single(log.Errors));
    }

    [Fact]
    public async Task PipePausesAndRetriesAfterRepeatedUnexpectedFailures()
    {
        using var stop = new CancellationTokenSource(TimeSpan.FromSeconds(5));
        var log = new TestLog();
        var failure = new UnauthorizedAccessException();
        int attempts = 0;
        var elapsed = Stopwatch.StartNew();
        await DocumentPipeLoop.RunAsync(_ =>
        {
            if (++attempts <= 2) throw failure;
            stop.Cancel();
            return Task.CompletedTask;
        }, log, stop.Token);
        Assert.Equal(3, attempts);
        Assert.Equal([failure, failure], log.Errors);
        Assert.True(elapsed.ElapsedMilliseconds >= 150);
    }

    [Fact]
    public async Task StartupFilesWaitForAttachBeforePosting()
    {
        var posts = new Queue<Func<Task>>();
        var opened = new List<string>();
        var inbox = new DocumentInbox(NullAppLog.Instance) { Post = posts.Enqueue };
        inbox.Open(File("ignored.wav"));
        inbox.Open(File("first.TMBR"));
        await Task.Run(() => inbox.Open(File("second.tmbr")));
        inbox.Resume();
        Assert.Empty(posts);

        inbox.Attach(() => false, file => { opened.Add(file.Name); return Task.CompletedTask; });
        Assert.Empty(opened);
        await posts.Dequeue()();
        Assert.Equal(["first.TMBR", "second.tmbr"], opened);
        Assert.Empty(posts);
    }

    [Fact]
    public async Task RecordingAndImportUnlockDrainInOrderAfterFailure()
    {
        var posts = new Queue<Func<Task>>();
        var opened = new List<string>();
        var log = new TestLog();
        var inbox = new DocumentInbox(log) { Post = posts.Enqueue };
        bool recording = true, importing = false;
        var release = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var failure = new InvalidDataException();
        inbox.Attach(() => recording || importing, async file =>
        {
            opened.Add(file.Name);
            if (file.Name == "bad.tmbr")
            {
                await release.Task;
                throw failure;
            }
        });

        inbox.Open(File("bad.tmbr"));
        inbox.Open(File("second.tmbr"));
        while (posts.TryDequeue(out var work)) await work();
        Assert.Empty(opened);
        recording = false;
        inbox.Resume();
        var first = posts.Dequeue()();
        Assert.False(first.IsCompleted);
        inbox.Open(File("third.tmbr"));
        await posts.Dequeue()();
        Assert.Equal(["bad.tmbr"], opened);
        importing = true;
        release.SetResult();
        await first;
        Assert.Same(failure, Assert.Single(log.Errors));
        Assert.Single(opened);
        importing = false;
        inbox.Resume();
        await posts.Dequeue()();
        Assert.Equal(["bad.tmbr", "second.tmbr", "third.tmbr"], opened);
    }

    [Fact]
    public async Task FailedFileDoesNotStopTheDrain()
    {
        var log = new TestLog();
        var posts = new Queue<Func<Task>>();
        var inbox = new DocumentInbox(log) { Post = posts.Enqueue };
        inbox.Open(File("bad.tmbr"));
        inbox.Open(File("good.tmbr"));
        string? last = null;
        inbox.Attach(() => false, file =>
        {
            if (file.Name == "bad.tmbr") throw new IOException();
            last = file.Name;
            return Task.CompletedTask;
        });
        await posts.Dequeue()();
        Assert.Equal("good.tmbr", last);
        Assert.IsType<IOException>(Assert.Single(log.Errors));
    }

    [Theory]
    [InlineData(-1)]
    [InlineData(0)]
    [InlineData(131073)]
    [InlineData(int.MaxValue)]
    public async Task InvalidPipeLengthStopsAtHeader(int length)
    {
        using var stream = new MemoryStream(BitConverter.GetBytes(length));
        Assert.Null(await DocumentMessage.ReadPathAsync(stream, default));
        Assert.Equal(sizeof(int), stream.Position);
    }

    [Fact]
    public async Task PipeReadsExactByteCountThroughUpperLimit()
    {
        foreach (var path in new[] { "x", "é.tmbr", new string('a', 131072) })
        {
            var bytes = Encoding.UTF8.GetBytes(path);
            using var stream = new MemoryStream([.. BitConverter.GetBytes(bytes.Length), .. bytes, 42]);
            Assert.Equal(path, await DocumentMessage.ReadPathAsync(stream, default));
            Assert.Equal(42, stream.ReadByte());
        }
        using var shortBody = new MemoryStream(BitConverter.GetBytes(1));
        await Assert.ThrowsAsync<EndOfStreamException>(() => DocumentMessage.ReadPathAsync(shortBody, default));
    }
}
