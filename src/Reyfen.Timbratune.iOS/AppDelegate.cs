using Avalonia;
using Avalonia.iOS;
using Foundation;
using Microsoft.Extensions.DependencyInjection;
using Reyfen.Timbratune.App;
using Reyfen.Timbratune.Audio.SoundFlow;
using Reyfen.Timbratune.Core.Audio;
using Reyfen.Timbratune.Core.Audio.Decoding;
using Reyfen.Timbratune.Core.Platform;
using Reyfen.Timbratune.Core.Storage;
using Reyfen.Timbratune.Shared.Platform;

namespace Reyfen.Timbratune.iOS;

/// <summary>
/// The process: Avalonia builds the app here, so the services (one container for the process:
/// one audio engine and recorder) are set up here too, as on Android.
/// </summary>
[Register("AppDelegate")]
public sealed class AppDelegate : AvaloniaAppDelegate<TimbratuneApp>
{
    // Keep notification tokens for the lifetime of the app delegate.
    private NSObject? _willResignActive;
    private NSObject? _didBecomeActive;
    private ServiceProvider? _services;

    public override bool OpenUrl(UIKit.UIApplication application, NSUrl url, NSDictionary options)
    {
        if (_services == null || !url.IsFileUrl || url.Path is not { } path ||
            !path.EndsWith(".tmbr", StringComparison.OrdinalIgnoreCase)) return false;
        _services.GetRequiredService<DocumentInbox>().Open(new(Path.GetFileName(path),
            () => Task.Run<Stream>(() => new DocumentStream(url, path))));
        return true;
    }

    // Keep Files' scoped permission for the entire asynchronous copy, including iCloud files.
    private sealed class DocumentStream : Stream
    {
        private readonly FileStream _stream;
        private NSUrl? _access;
        public DocumentStream(NSUrl url, string path)
        {
            if (url.StartAccessingSecurityScopedResource()) _access = url;
            try { _stream = File.OpenRead(path); }
            catch { _access?.StopAccessingSecurityScopedResource(); throw; }
        }
        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                try { _stream.Dispose(); }
                finally { Interlocked.Exchange(ref _access, null)?.StopAccessingSecurityScopedResource(); }
            }
            base.Dispose(disposing);
        }
        public override bool CanRead => true;
        public override bool CanSeek => true;
        public override bool CanWrite => false;
        public override long Length => _stream.Length;
        public override long Position { get => _stream.Position; set => _stream.Position = value; }
        public override int Read(byte[] buffer, int offset, int count) => _stream.Read(buffer, offset, count);
        public override long Seek(long offset, SeekOrigin origin) => _stream.Seek(offset, origin);
        public override void Flush() { }
        public override void SetLength(long value) => throw new NotSupportedException();
        public override void Write(byte[] buffer, int offset, int count) => throw new NotSupportedException();
    }

    protected override AppBuilder CreateAppBuilder()
    {
        Shared.Motion.Reduced = UIKit.UIAccessibility.IsReduceMotionEnabled;
        _willResignActive ??= UIKit.UIApplication.Notifications.ObserveWillResignActive(
            (_, _) => Shared.Motion.Pause());
        _didBecomeActive ??= UIKit.UIApplication.Notifications.ObserveDidBecomeActive((_, _) =>
        {
            Shared.Motion.Reduced = UIKit.UIAccessibility.IsReduceMotionEnabled;
            Shared.Motion.Resume();
        });

        _services = BuildServices();
        return AppBuilder.Configure(() => new TimbratuneApp(_services)).UseiOS(this);
    }

    protected override AppBuilder CustomizeAppBuilder(AppBuilder builder) =>
        // Apple Color Emoji covers the UI's emoji, so unlike Android no font of our own is needed.
        base.CustomizeAppBuilder(builder).WithInterFont();

    private static ServiceProvider BuildServices()
    {
        MiniaudioFramework.Prepare();
        IosAudioSession.Configure();

        var paths = new DataPaths(IosFolders.Documents);
        var services = new ServiceCollection().AddTimbratune();
#if OFFICIAL_ENGINE
        services.AddSingleton<Core.Analysis.IAnalysisEngine>(sp => sp.InitializeEngine(new AppleAnalysis()));
#endif
        services.AddSingleton(paths);
        services.AddSingleton<IPlatformInfo>(new PlatformInfo
        {
            IsMobile = true,
            CanOpenDataFolder = false,
            DataFolderHint = "Files app › On My iPhone (or iPad) › Timbratune › takes · add or copy takes there",
            CanShare = true,
            CanRunProcesses = false,
        });
        services.AddSingleton(_ => new SoundFlowAudio());
        services.AddSingleton<IAudioDecoderProvider>(sp => new MiniaudioDecoderProvider(sp.GetRequiredService<SoundFlowAudio>));
        services.AddSingleton<IAudioRecorder>(sp => new IosRecorder(sp.GetRequiredService<SoundFlowAudio>().CreateRecorder()));
        services.AddSingleton<IAudioPlayer>(sp => sp.GetRequiredService<SoundFlowAudio>().CreatePlayer());
        services.AddSingleton<IPermissions, IosPermissions>();
        services.AddSingleton<IFileSharer, IosFileSharer>();
        services.AddSingleton<IDeviceInfo, IosDeviceInfo>();
        // Settings in Library/Application Support, not with the takes in Documents (which the Files app shows).
        services.AddSingleton<IDataStore>(new FileSystemDataStore(IosFolders.ApplicationSupport));
        return services.BuildServiceProvider();
    }
}
