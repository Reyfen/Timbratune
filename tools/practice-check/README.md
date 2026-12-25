# Native practice checks

This executable hosts the app with Avalonia Headless and Skia. It requires a new output directory, replays a WAV into the recording service and keeps its files under that directory. The regular app does not load this project. The run leaves PNGs and a disposable data folder containing test recordings. Keep them out of source control.

## Run locally

From the repository root in a fresh PowerShell session with the .NET 10 SDK, use these commands.

```powershell
$env:TIMBRATUNE_DATA_DIR = Join-Path $PWD ("obj/practice/" + [guid]::NewGuid().ToString("N"))
$env:TIMBRATUNE_FAKE_MIC = (Resolve-Path "tests/Reyfen.Timbratune.Core.Tests/Fixtures/vctk_f339.wav").Path
dotnet run -c Release --project tools/practice-check -- widths exercise audio scroll split switcher empty pitchstats
```

The standard run uses the engine available in the checkout. The optional Windows private build requires the separate engine package and a development-signed test executable. The native run also requires all four Read measurements to become valid during speech.

## Coverage

- With no switches the tool draws eight viewport sizes, both themes, one-line headings at all three library densities, selection, deletion, Settings, Read, the text editor, Pitch match and the range selector. Add `quick` for the first viewport only.
- `widths` checks the recording controls at both sides of their breakpoint, near the navigation transition and in a wide window.
- `exercise` covers holds and drags, waveform edge clicks, gaps and dragging while paused, duplicate titles, export and re-import, legacy metrics, access denied, reference suppression, preset-relative pitch ranges, text editing, anchoring, selecting and clearing both libraries, and deletion with protected presets.
- `audio` replays the speech fixture through Read and Analysis, checks saving and cues, and switches live graph windows.
- `scroll` drags the vertical thumb and pages in both directions.
- `split` resizes across the Read breakpoint, saves a recording while watching Analysis, edits the original text, then shares and reopens its archive. It verifies that the personal library is preserved and that there is no unread notification in the split layout.
- `switcher` adds 24 recordings and checks both rows while resizing with an older take selected.
- `pitchstats` compares Pitch match to the recording graph and checks recent point revisions and speech resuming after a pause. It uses the replay fixture by default or accepts additional WAV paths as arguments.
- `empty` checks single, missing and deleted recordings. These mutations are restricted to the disposable library.

The initial cards use the design's example values for geometry. Live measurements use the recording pipeline. Player output, device permission and the share destination are test doubles. Check real microphone capture, speaker output and routing, mobile keyboards, OS share sheets, system appearance, accessibility settings and safe areas on physical devices before release. See `design/practice/QA.md` for the complete acceptance matrix.
