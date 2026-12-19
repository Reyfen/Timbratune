# TimbraTune desktop with 0.4.9

[Run the Windows app](../../../publish/Timbratune-0.4.9-PC/Reyfen.Timbratune.Desktop.exe) · [Silent test](Demo.cmd) · [Standalone scorer](../live049/README.md)

Use **Record** and speak normally for at least 10 seconds. **Stop & analyze** saves the audio and a separate score. The main executable uses the normal TimbraTune library. The silent test opens the same executable with fixture speech as its microphone and a separate demo library. Select Record and Stop in that window. The fixture ends after about 38 seconds.

- Pitch retains the fast contour, average and register analysis. The second number is the median voiced pitch from the scorer over the last two seconds, then the whole take.
- Size uses the tracked formant ceiling and the F3/F4 estimate from 0.4.0, in apparent cm. The live view summarizes loud vowel cores over roughly two seconds.
- Weight uses only the frozen adjusted 0.4.9 scorer. Two seconds of samples are required. The live analysis checks for a new window every 200 ms. It keeps at most one pending window and skips missed intervals. A pause, insufficient periodic energy or an outdated estimate leaves a gap. The input meter is a peak in dBFS over the latest 100 ms.
- The score is continuous from 1 (light) to 7 (heavy). The colored bands are rough guides. A single whole-file estimate is used through 180 seconds. For longer audio the card identifies an average of the measurable, equal-length sections. The saved trace shows the live estimates with the final score dashed. Audio imports sample two-second windows for trends. Converted inputs use mono 44.1 kHz on the same 16-bit sample grid as live takes. This keeps small resampling artifacts in pauses from becoming voiced frames. The original audio stays intact. Imported .tmbr archives keep their original measurements.
- The archive preserves the spectral dB measurements, separate score and model ID. Historical takes keep their existing scale. A missing worker is reported as unavailable. Other measurements and audio can still be saved. If the worker fails, restore the model environment and restart the app.

## Build locally

The 0.4.9 build uses .NET 10, Python 3.11 and the existing [local workbench](../live049/README.md). It starts an offline Python worker using the absolute workbench path recorded at build time. Keep that checkout and its cached models in place. The build is specific to this research PC. A fresh clone lacks these local assets. The other platforms continue to use native analysis. Set `-p:Weight049=false` to build the desktop without the worker. With no override the desktop project enables it if the adjusted fit exists locally.

From the project root, after restoring dependencies, run

```powershell
dotnet publish src/Reyfen.Timbratune.Desktop -c Release --no-restore -p:Weight049=true -o publish/Timbratune-0.4.9-PC
```

## What was checked on this PC

Two consecutive timed replays produced a saved score and trace. The first 23 s replay had two frame gaps over 50 ms, both in the first 0.4 s. The next 12 s replay had none. The first saved WAV scored 4.65 in the app and 4.64784 with the independent offline replay of the same model.

The conversion check compared each original 44.1 kHz mono WAV with a 48 kHz stereo copy made by linear interpolation, casting to PCM16 and duplicating the channel. The table gives absolute differences in the displayed results. The four short clips are the bundled VCTK fixtures. The 23.05 s segment spans multiple speakers. This checks format sensitivity only. It cannot establish microphone robustness or perceptual accuracy.

| Input | Mean pitch (Hz) | Voiced median (Hz) | Size (cm) | Weight (1–7) |
| --- | ---: | ---: | ---: | ---: |
| f294 | 0.03 | 0.2 | 0.01 | 0.04 |
| m311 | 0.10 | 0.1 | 0.00 | 0.01 |
| f339 | 0.01 | 0.4 | 0.01 | 0.03 |
| m345 | 1.41 | 0.0 | 0.04 | 0.04 |
| Mixed | 0.05 | 0.3 | 0.24 | 0.01 |

## Repeatable app check

The opt-in check uses a fresh library and the normal recording commands. It exercises two consecutive recordings, including a narrower window. It renders application visuals directly to PNG. Frame timing is from Avalonia animation callbacks, excluding the interval used to save the live PNG. The steady measurement starts at three seconds. Display presentation and physical microphone reliability require separate hardware testing.

```powershell
python tools/weight-bench/check049/fixture.py
dotnet build src/Reyfen.Timbratune.Desktop -c Release -p:Weight049=true -p:WeightCheck=true
$wav = "tools/weight-bench/obj/main049/check.wav"
$out = "tools/weight-bench/obj/main049/run-" + [guid]::NewGuid().ToString("N")
dotnet src/Reyfen.Timbratune.Desktop/bin/Release/net10.0/Reyfen.Timbratune.Desktop.dll --check049 $wav $out
Get-Content "$out/summary.json","$out/repeat/summary.json"
```
