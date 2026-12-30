using Avalonia;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.iOS;
using Avalonia.Platform.Storage;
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
        // Avalonia reports files opened from Files or a share sheet here, on launch and later.
        ((IAvaloniaAppDelegate)this).Activated += OpenDocuments;
        return AppBuilder.Configure(() => new TimbratuneApp(_services)).UseiOS(this);
    }

    private void OpenDocuments(object? sender, ActivatedEventArgs args)
    {
        if (args is not FileActivatedEventArgs opened) return;
        var inbox = _services!.GetRequiredService<DocumentInbox>();
        // The storage file holds Files' scoped permission while the stream is open.
        foreach (var file in opened.Files.OfType<IStorageFile>())
            // The path's name keeps the extension; Name is the display name, which may hide it.
            inbox.Open(new(Path.GetFileName(file.Path.LocalPath), file.OpenReadAsync));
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
