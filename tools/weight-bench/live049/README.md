# TimbraTune live weight · 0.4.9 adjusted

[Open the local PC build](../../../publish/WeightLive049/TimbraTune-Weight-0.4.9.exe) · [Frozen scorer](../train049/README.md)

A stand-alone desktop test window for this research PC. The installed TimbraTune application, its settings and its recording library are untouched. The test window uses the frozen adjusted 0.4.9 estimator throughout. It never uses the later trackers, fits a profile or changes model parameters.

## Use

1. Wait for the microphone button to light up. Select the Windows default or another input. **Try demo** runs recorded speech silently. It uses no microphone or speakers.
2. Select **Start microphone** and speak. The input meter shows the peak over a recent 50 ms interval with visual decay. Weight and median voiced pitch use the last two seconds and update five times per second. One is light and seven is heavy. Gaps mean there was insufficient recent voiced speech or the result was stale.
3. Choose **Stop and analyze**. The app recomputes the whole take with 0.4.9's original duration blend. The dashed line marks that result. The green trace keeps the live estimates. A take under ten seconds is a preview and at least two seconds are required. The maximum is three minutes.

Audio stays in memory. There is no playback, calibration, telemetry or take export. Close the window to end a session. The next take replaces the last graph. Keep the executable in the project tree because it needs the local workbench, Python 3.11 and .NET 10. For another interpreter set `TIMBRATUNE_PYTHON` to its absolute path. If startup fails, check `obj/live049/error.log` under the bench.

## Implementation

- Avalonia and SoundFlow use the versions already pinned by TimbraTune. The audio callback only copies mono 44.1 kHz samples into a fixed buffer. The UI follows the display clock and eases the final chart segment over 130 ms. It never waits synchronously for analysis or a microphone to stop.
- A single consumer snapshots the latest two seconds on a 200 ms sample grid. A late worker skips obsolete requests. All input samples remain available for the whole-take pass. The UI leaves gaps at pauses and when falling behind. The display suppresses readings with less than 150 ms of periodic support or fewer than five measurement rows. A 550 ms unvoiced tail hides the live result. These checks only gate speech. Confidence remains uncalibrated.
- The frozen 0.4.0 feature assemblies are inputs required by 0.4.9. Only the adjusted 0.4.9 model produces scores. The Python worker checks the historical hashes, loads the ONNX session and routed model arrays once, overlaps the embedding with source analysis, and calculates only the phase features the fitted correction uses. Samples and feature rows pass through local pipes.
- The separate whole-take estimate can differ from the live trace because speech content and context change and the original model adjusts its blend with duration. Short-window agreement with listener judgments is unverified.

## Reproduction on the research PC

From `tools/weight-bench` with the original local feature probes, frozen archives and package directories in `obj`. The app uses existing TimbraTune fixtures and the research Python environment. No training or data fetch is needed. A fresh clone lacks the local model files.

```powershell
dotnet publish live049 -c Release -p:UsedAvaloniaProducts= -o ../../publish/WeightLive049
python -I -B live049/verify_live.py ../../publish/WeightLive049/TimbraTune-Weight-0.4.9.dll
dotnet ../../publish/WeightLive049/TimbraTune-Weight-0.4.9.dll --check obj/live049/normal
dotnet ../../publish/WeightLive049/TimbraTune-Weight-0.4.9.dll --check obj/live049/small --sustained
```

The Python check compares the executable with the unchanged offline model for 13 windows, four full fixtures and a combined take, checks silence and exercises four routing branches. The app checks use a paced local audio source, an offscreen Avalonia window, three rendered bitmaps and a short second take. Append `--list-inputs` to enumerate devices without opening the microphone. `stats.json` reports animation callback intervals. The timing summary excludes the live PNG capture interval, with the maximum including it recorded separately as `allFrameMax`. The app also writes per-window feature and total scoring times to `times.csv`.

### Local PC checks, 18 December 2026

| Replay | Windows processed | Scoring median / p95 / max | Mean fps | Longest frame including capture | Whole score time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Speech with pauses, 906 × 676 | 181/181 | 63 / 77 / 98 ms | 59.99 | 40.0 ms | 1.14 s |
| Sustained speech, 690 × 582 | 181/181 | 75 / 89 / 145 ms | 59.99 | 33.3 ms | 1.08 s |

Both runs ingested all 1,675,800 samples in 38 seconds. No frame interval exceeded 50 ms. The first run showed 104 voiced results and gaps elsewhere. The sustained run showed 181 voiced results. The short second take cleared prior data. Five recording inputs were enumerated. These tests cover app rendering, scheduling and inference on this machine. They do not measure display scanout, the physical microphone driver or perceptual accuracy.

On the same PC, all 18 score comparisons were within 0.000001 points of the offline scorer. Silence and a white-noise sample returned no score. The full pass over 180 seconds of repeated fixture speech took 4.91 seconds. These timings exclude application startup.
