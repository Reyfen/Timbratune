# Timbratune 0.4.0

## What’s public and what’s closed

The app’s interface, graphs, recording, playback and file management are **source-available** under the [project license](LICENSE.md). **The new analysis engine is closed source.** We’re keeping new engine code and future model updates private to make it harder to copy the engine into another app. Voice analysis still runs on your device, without an account or internet connection.

We’re still proud of **0.3.2**, the last release with a fully published engine. As of December 2026, we think it’s well ahead of most voice-training apps we’ve tried. You could already watch pitch, resonance, spectral weight and phrasing together as you spoke, then compare takes. All of it worked offline.

Earlier engine code and model files were published during development.

### Security questions

If you have questions about how the closed engine handles your audio, or you’ve found a possible security issue, [email me at reyfen.support@proton.me](mailto:reyfen.support@proton.me). I’m happy to discuss it privately. Please leave recordings and personal data out of your first email.

## iPhone and iPad testing

This branch prepares Timbratune 0.4.0 for TestFlight. The official build uses the private engine on iOS and iPadOS 15.1 or later. Community builds use the public 0.3.2 analyzer, which reports spectral weight and formants. The new perceived weight and size estimates require the private engine.

See [iOS build instructions](IOS.md) for the community project and the official signing workflow.
