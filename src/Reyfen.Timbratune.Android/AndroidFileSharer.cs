using Android.App;
using Android.Content;
using Reyfen.Timbratune.Shared.Platform;

namespace Reyfen.Timbratune.Android;

/// <summary>
/// The Android share sheet: the file is written to cache/share/ and handed to the chosen app as
/// a content:// URI from <see cref="ShareFileProvider"/>, with read permission for that app only.
/// </summary>
internal sealed class AndroidFileSharer(Func<Activity?> currentActivity) : IFileSharer
{
    // Shared files stay a while (the receiving app may still be uploading one), then go.
    private static readonly TimeSpan KeepFor = TimeSpan.FromHours(1);

    public Task ShareAsync(string title, string fileName, string mimeType, Func<Stream, Task> write) =>
        ShareManyAsync(title, mimeType, [new ShareFile(fileName, write)]);

    public async Task ShareManyAsync(string title, string mimeType, IReadOnlyList<ShareFile> files)
    {
        var activity = currentActivity() ?? throw new InvalidOperationException("the app isn't in front");
        var dir = Path.Combine(activity.CacheDir!.AbsolutePath, "share");
        Directory.CreateDirectory(dir);
        foreach (var old in Directory.EnumerateFiles(dir))
            if (DateTime.UtcNow - File.GetLastWriteTimeUtc(old) > KeepFor) File.Delete(old);

        var paths = new List<string>();
        foreach (var file in files)
        {
            var path = Path.Combine(dir, Path.GetFileName(file.Name));
            await using (var target = File.Create(path))
                await file.Write(target);
            paths.Add(path);
        }
        var uris = paths.Select(path => AndroidX.Core.Content.FileProvider.GetUriForFile(
            activity, ShareFileProvider.AuthorityOf(activity), new Java.IO.File(path))!).ToArray();
        var send = new Intent(uris.Length == 1 ? Intent.ActionSend : Intent.ActionSendMultiple);
        send.SetType(mimeType);
        if (uris.Length == 1) send.PutExtra(Intent.ExtraStream, uris[0]);
        else send.PutParcelableArrayListExtra(Intent.ExtraStream, uris.Cast<global::Android.OS.IParcelable>().ToList());
        var clip = ClipData.NewRawUri(files[0].Name, uris[0])!;
        foreach (var uri in uris.Skip(1)) clip.AddItem(new ClipData.Item(uri));
        send.ClipData = clip;
        send.AddFlags(ActivityFlags.GrantReadUriPermission);
        (currentActivity() ?? activity).StartActivity(Intent.CreateChooser(send, title));
    }
}

/// <summary>
/// Serves cache/share/ (Resources/xml/share_paths.xml) to the app a file is shared with.
/// Declared here rather than in the manifests, so the normal and the profiling manifest both get it.
/// The authority follows the app id (the build fills in ${applicationId}), so a build with another
/// id (e.g. the research and profiling builds, tools/phone-bench) installs next to the app.
/// </summary>
[ContentProvider(["${applicationId}.fileprovider"], Exported = false, GrantUriPermissions = true)]
[MetaData("android.support.FILE_PROVIDER_PATHS", Resource = "@xml/share_paths")]
internal sealed class ShareFileProvider : AndroidX.Core.Content.FileProvider
{
    public static string AuthorityOf(Context context) => context.PackageName + ".fileprovider";
}
