> **Update, 18 December 2026**  Work resumed after the restart. The replay, new tracking comparisons and interactive review are complete. See [results and current commands](README.md). The original checkpoint is preserved below.

# Paused 18 December 2026 · TimbraTune 0.4.11

The owner asked to stop for a PC restart. No experiment or background job is running. Resume only on request. The branch is codex/vocal-weight-research. All generated data stay on this PC in tools/weight-bench/obj/weight0411. Keep that folder and its older siblings. All current results survived to disk. No app, label, exclusion or calibration changes. No playback. Leave unrelated workspace files alone.

## Where we stopped

- Renamed the prior study to [0.4.10](../train0410/README.md) in c41f1f2. Its report passed verification. The local old URL redirects. Current research is 0.4.11, next is 0.4.12.
- [Plan](PLAN.md) and [blind choices](choices.csv). The choices were committed in 1de0824 before scoring. The randomization put the light side on the right in every original pair. Do not silently rerandomize and claim a new blind test. The answer to the user's question is that I could not reliably tell. Raw 4/7 original, 4/8 simulated. With common pitch and corrected harmonic strips 5/7 and 5/8. Repeated speakers, only one original pair both ≥10 s. Score match used the 0.4.10 midpoint plus mic candidate within .05. See visual.csv, pairs.csv and blind/*.png. N7 is the long pair.
- All runs completed through frames411.py. The last measurement compared stable frames matched on pitch, three resonance peaks and relative level. Among original-score partners requiring ≥5 matched frames per pair, H1 relative to level was larger for 6/6 light speakers but the median difference was only .096 dB. At ≥10 frames this fell to 4/6. Inspect frames.csv, frame-matches.csv, same-voices.csv, partners.csv, cues.csv and overlap.csv. On the exact same 35 original partner comparisons the H1 ordering fell from 79% to 56% through simulated mics with equal weighting by light speaker.
- Two signed tracker approaches ran, 60 settings each. None preserved every teacher check. The delta correction improved the hard Praat teacher test from 2/12 to 9/12, Rubber Band from 5/12 to 8/12 and both hard DSFD tests from 0/3 to 3/3. It hurt ordinary four-device comparisons from 29/32 to 24/32. See teacher.csv, delta.csv, devices.csv, directions.csv, controls.csv. Synthetic changes and effort are proxies.
- 180 absolute variants did not recover any of the 15 missed light readings. Follow-up harmonic pilot with four cues at .24 recovered three readings from two people and added two false light readings relative to 0.4.10. First harmonic at .36 improved light error .431 to .371 but worsened long error .412 to .432. In ordering.csv the first harmonic improved ordering across alternative partners from .614/.597 to .724/.703, original/simulated. See panel.csv, harmonics.csv, intervals.csv and external.csv. No candidate ready for release. Exploratory, repeated panel, do not claim independent listener confirmation.
- Work left if requested: check whether a cue supporting the sign of a pitch correction can protect genuine changes in relative tracking. Compare against the tracker and fixed pitch correction. Then consolidate the interactive matched spectrogram review with balanced display and reveal, results, reproducible runner, checks and documentation. No 0.4.11 report yet. The local commits including this checkpoint still need pushing when work resumes.

## Reproduction if needed

Existing outputs can be read directly. No need to rerun after reboot. Use Windows PowerShell from tools/weight-bench with the existing Python environment. The full sequence already executed is below. Use python -B train0411/<name>.py with these paths. The two blind calls take draw then score as separate arguments. The Rubber Band step caches 23 batches. Leave private audio and generated results out of Git.

```powershell
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
$env:MKL_NUM_THREADS='1'
$env:PYTHONUTF8='1'
$env:HF_HUB_OFFLINE='1'
$env:HF_HOME="$pwd/obj/weight043/hf"
$env:HF_HUB_DISABLE_TELEMETRY='1'
$env:PYTHONPATH="$pwd/train0411;$pwd/train0410;$pwd/validate049;$pwd/train049;$pwd/train048;$pwd/train047/study;$pwd/train047;$pwd/train046;$pwd/train045;$pwd/train044;$pwd/obj/weight043/packages;$pwd/obj/kit-build/WeightLab/runtime/packages;$pwd;$pwd/obj/arrow"
```

Run blind411 draw, blind411 score, acoustic411, rubber411, choose411, delta411, external411, absolute411, cue411, audit411, frames411. Adaptive411 is imported by the scripts.
