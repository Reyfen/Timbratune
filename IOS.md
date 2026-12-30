# iOS

The iOS head (`src/Reyfen.Timbratune.iOS`) builds the same app for iPhone and iPad. Like the
Android head it's not in `Timbratune.slnx`. iOS apps can only be built and signed on macOS with
Xcode. The GitHub Actions workflow in `.github/workflows/ios.yml` can optionally send a signed build to TestFlight.

## Local 0.4.1 status

The app declares a `.tmbr` document type. Once services exist, `OpenUrl` accepts local file URLs ending in `.tmbr` and queues a request. The inbox waits for startup, recording, other imports and overlays to finish. When the importer opens the stream, it requests security-scoped access, copies the archive and releases any granted access when the stream closes or opening fails. Each import gets a local number alongside the original, for example `#15 · from take-6`. Exports preserve the original number or leave it unknown if absent.

Test a cold launch, opening a second archive while busy, a duplicate source number and a file stored in iCloud Drive. Confirm the source remains unchanged and that exporting preserves the embedded number. The Windows Release solution run passed all 304 tests. It excludes the iOS head. The plist declarations were checked separately on Windows. This branch has no 0.4.1 device or TestFlight validation yet.

## Signing and distribution

| | |
|---|---|
| Bundle id | `pl.eleanorakagner.timbratune` (App ID "Voice Trainer") |
| Team | `HJJG5KZRGJ` |
| Profile | `Timbratune AppStore` (App Store distribution) |
| Home-screen name | Timbratune |
| Minimum iOS | 15.1 for official builds, 15.0 for community builds. Both support iPhone and iPad (arm64) |
| Apple version | Three fields from `Directory.Build.props`. The independent Apple build counter is the workflow run number. |
| In-app version | The footer uses the four-part build number, including the revision from the verified engine framework. Use `AppInfo.VersionText` for the same label in Settings. |
| Export version | A branch build writes the four-part version to `app_version`. A release tag or `--release` writes the three-part public version. |

For a build with engine 0.4.0.38, the app shows `v0.4.0.38` while Apple lists `0.4.0` and a separate build counter. The export identifies the app that wrote the file. An older take may have been analyzed by an earlier engine. Select the release build before App Store submission because promoting an existing TestFlight binary does not change its embedded version.

## Building

The community app uses the published 0.3.2 analyzer. Build the iOS project with Xcode 26.0.x, the .NET 10 SDK and the iOS workload. Omit `PrivateEngineDir`.

For an official TestFlight build on this branch, first run the private device framework builder. Copy the completed run ID and the SHA-256 printed for `TimbratuneEngine-ios-arm64.zip` from its log. In Actions, select **iOS**, then **Run workflow** on `main`. Supply those two values. Enable **Upload to TestFlight** to send the signed app to Apple. Upload is off by default.

The runner verifies the binary package before installing the signing material. The final checks cover nested signatures, app version, device families, engine, audio, graphics and licenses. The public workflow retains neither the engine archive nor an IPA artifact. Apple processes uploaded builds before they become available to testers.

On a Mac with the certificate in the keychain and the matching provisioning profile installed, set `TT_ENGINE_ARCHIVE` to the framework ZIP path and `TT_ENGINE_SHA256` to the digest from the private log. Run `bash scripts/build-ios.sh --build-number N`. Add `--upload` only for a TestFlight upload.

## Secrets (one-time setup)

Repository › Settings › Secrets and variables › Actions › New repository secret:

| Secret | What |
|---|---|
| `IOS_ENGINE_ARTIFACT_READ` | Owner-managed read access to Actions artifacts in the private engine repository. No source or write permission is needed. |
| `IOS_P12_BASE64` | The Apple Distribution certificate (`.p12`), base64 |
| `IOS_P12_PASSWORD` | Its password |
| `IOS_PROFILE_BASE64` | `Timbratune AppStore` (`.mobileprovision`), base64 |
| `ASC_KEY_ID` | App Store Connect API key id |
| `ASC_ISSUER_ID` | Its issuer id |
| `ASC_P8` | The key's `.p8` file, as text or base64 |
| `ASC_APP_ID` | Optional: the app's Apple ID, a number (App Store Connect › the app › App Information). Without it the upload looks the app up by bundle id. |

Base64 of a file in PowerShell, copied to the clipboard:

```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("C:\path\to\cert.p12")) | Set-Clipboard
```

The API key: App Store Connect › Users and Access › Integrations › App Store Connect API › Team
Keys, role **App Manager**. The `.p8` downloads only once. The app record must exist before the
first upload: App Store Connect › Apps › + › New App, bundle id `pl.eleanorakagner.timbratune`.

The profile expires a year after it was made, the certificate too: renew them in the developer
portal, then update the secrets.

## What the head does

- **Storage**: takes in `Documents/takes`, which the Files app shows (On My iPhone › Timbratune;
  `UIFileSharingEnabled`), so takes can be copied in and out like the Android app folder.
  Settings go in `Library/Application Support`.
- **Audio session**: play-and-record, playback on the loudspeaker, **measurement mode** (no
  automatic gain, noise suppression or echo cancellation on the analysed voice), preferred
  44.1 kHz. Bluetooth headset microphones (8–16 kHz) aren't offered.
- **Microphone permission**: asked at the first recording (`NSMicrophoneUsageDescription`).
- **Crashes**: fatal .NET exceptions are written to `Documents/crash.txt` (Files app ›
  Timbratune), newest first (`CrashLog`). A Release build's own log lines show as `<private>`
  in the device log, so this file is where the reason is. Over USB from Windows:
  `pymobiledevice3 syslog live` (the log) and `pymobiledevice3 apps afc --documents
  pl.eleanorakagner.timbratune` (the file), with Apple Devices installed for the driver.
- **Share sheet**: `UIActivityViewController` from `Library/Caches/share`.
- **miniaudio**: SoundFlow 1.4.1 ships it as `miniaudio.framework`, embedded and signed in the
  bundle's `Frameworks/` (`NativeReference`). SoundFlow's own resolver looks for it under
  `runtimes/ios-arm64/native/` in the app, where the App Store doesn't allow frameworks.
  The runtime swallows that failure and asks `AssemblyLoadContext.ResolvingUnmanagedDll` last;
  `MiniaudioFramework.Prepare()` answers it with the embedded framework. Drop it if a later
  SoundFlow finds the framework itself.
- **SoundFlow runs in the interpreter** (`MtouchInterpreter` `-all,SoundFlow`), everything else
  ahead of time: its audio callback is an instance method handed to miniaudio, whose
  native-to-managed wrapper iOS's ahead-of-time compilation can't make. Its cost on the audio
  thread isn't measured yet.
- **SkiaSharp**: Avalonia's renderer needs `SkiaSharp.NativeAssets.iOS` referenced by the head
  (it arrives without its build file otherwise, so no `libSkiaSharp.framework`), and SkiaSharp's
  iOS assembly: for `net10.0-ios26.0` NuGet picks the generic one, which can't load the framework.
  The `UseSkiaSharpForIos` target swaps it; `build-ios.sh` checks both in the `.ipa`.
- **Icon**: `Assets.xcassets/AppIcon.appiconset/icon-1024.png`, drawn by
  `scripts/make-ios-icon.py` (the Android icon's design at 1024 px, square and opaque).

## Not done yet

- **M4A/AAC import** (Voice Memos, most phone recordings): the managed WAV/AIFF and miniaudio
  MP3/FLAC decoders are all there is. An AVFoundation decoder provider (`AVAudioFile`), like
  `Audio.Android`'s MediaCodec one, would cover it.
- **Interruptions** (a call, Siri, another app taking the microphone): not handled yet; recording may
  stop without the app knowing.
- **Opening `.tmbr` files** from other apps (document types) isn't declared.
- **Simulator**: no miniaudio for it in SoundFlow, so devices only.
- Not measured on a phone yet: speed of the live analysis on iOS (Mono AOT), rendering (OpenGL
  ES, Avalonia's default; Metal is marked experimental).
