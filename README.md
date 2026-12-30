# Timbratune 0.4.0

## [Download the official builds](https://github.com/Reyfen/Timbratune/releases/tag/v0.4.0)

- **Windows x64** — Download the EXE and its matching .ttsig file. Keep both in the same folder with their original names.
- **Linux x64** — Install the Debian package or extract the AppImage archive and run the AppImage.
- **Android 8.0 and newer** — Use the APK on an ARM64 device. For updates, use the same distribution channel as your current installation.

## What’s public and what’s closed

The app’s interface, graphs, recording, playback and file management are **source-available** under the [project license](LICENSE.md). **The new analysis engine is closed source.** We’re keeping new engine code and future model updates private to make it harder to copy the engine into another app. Voice analysis still runs on your device, without an account or internet connection.

We’re still proud of **0.3.2**, the last release with a fully published engine. As of December 2026, we think it’s well ahead of most voice-training apps we’ve tried. You could already watch pitch, resonance, spectral weight and phrasing together as you spoke, then compare takes. All of it worked offline.

Earlier engine code and model files were published during development.

### Security questions

If you have questions about how the closed engine handles your audio, or you’ve found a possible security issue, [email me at reyfen.support@proton.me](mailto:reyfen.support@proton.me). I’m happy to discuss it privately. Please leave recordings and personal data out of your first email.

## Building the community app

This repository includes the readable 0.3.2 analyzer. It runs locally on the shared `IAnalysisEngine` interface. Its `Initialize` method logs that no setup is needed and returns success. No private credentials, binaries or model downloads are required. The community analyzer measures spectral weight and formants. The official 0.4.0 engine adds perceived weight and size estimates.

In the 0.4.1 client, new community recordings and live charts show vocal weight in dB. The community engine gives a rough estimate from spectral tilt. It cannot be compared with the official estimate. Both builds open either kind of take, and the comparison chart shows only the selected weight method. Older community takes still show spectral tilt. Cards use a decimal point and two decimal places for the reading, percentiles and bar limits.

On the first normal launch of a published Windows or Linux build, choose **Yes** or **Not now** to open `.tmbr` files with Timbratune. Change your answer in **Settings → On this device**. Turning it off removes the entries Timbratune created if they are still unchanged. Your system may ask you to select the default app. You can always open files with Import.

With the .NET 10 SDK installed, run `dotnet test Timbratune.slnx` for the desktop test suite or `dotnet run --project src/Reyfen.Timbratune.Desktop` for the desktop app. For Android, install the Android workload and SDK and build `src/Reyfen.Timbratune.Android`. For iPhone and iPad see [iOS build instructions](IOS.md). Leave `PrivateEngineDir` unset for community builds.

## Official builds

Official builds use a native engine package from the private build process. The manual Android and iOS workflows on `main` require the private run ID and the SHA-256 of the corresponding binary archive. Both verify the archive before signing. Neither publishes a downloadable app artifact. Store uploads are off by default.

See the [license](LICENSE.md) and [third-party notices](THIRD-PARTY-NOTICES.md) before distributing a build.
