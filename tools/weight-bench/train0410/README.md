# TimbraTune 0.4.10 experiments on vocal weight

[Local interactive report](../obj/weight0410/index.html) · [Initial plan](PLAN.md) · [Previous 94 disagreements](../validate049/DISAGREEMENTS.md)

Keep 0.4.9 adjusted as the comparison. The new absolute and relative methods are research candidates. No change to app behavior, listener votes, five exclusions, recording workflow or calibration defaults. No audio or trained weights are distributed here.

## Pitch edits and light speech

Use the adjusted version of 0.4.9 for every baseline below. Lower scores mean lighter on the continuous 1–7 scale. The development panel has 125 speakers with four ratings each, including 16 below 3.4. Each person has an original and a simulated recording. Only 14 recordings reach ten seconds, two of them light. The 32 light readings share 16 speakers.

Rebuild each training-fold estimate and verify the corresponding held-out reference. Fit a small ridge correction to counteract score changes between different pitch, tract and channel versions of the same training speech. Use separate comparisons against a zero-shift reconstruction. Compare anchoring to the existing estimate with a partial correction of listener error using inner-fold residuals. Use a smooth extra weight on low listener scores. The earlier 3× directional cost remains an evaluation criterion.

Ten rounds of five folds keep each person out of their own fit. Four of 256 settings passed the initial development checks and none passed all secondary checks. The best on pitch among the four used a soft gate. Thirty-two follow-up settings tested bounded corrections around four finalists. No setting passed the stricter checks. We retained a hard light protection example for analysis. Its error on long recordings increased by 0.0073, above the 0.005 tolerance. The microphone and midpoint experiments came later, after looking at transfer results. All estimates are exploratory. We have no fresh compatible listener panel.

| Variant | WORLD ±3 | Light ±3 | EARS ±5 | EARS Praat ±3 | Overall error | Light error | Heavy error | Long error | Real mic gap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.4.9 adjusted | .306 | .323 | .460 | .287 | .390 | .440 | .435 | .395 | .135 |
| Unprotected | .164 | .186 | .257 | .251 | .379 | .458 | .429 | .413 | .144 |
| Soft protection | .209 | .301 | .291 | .256 | .384 | .433 | .431 | .417 | .143 |
| Protect through 3.4 | .239 | .292 | .363 | .268 | .385 | .433 | .435 | .402 | .137 |
| Through 3.4 + half mic correction | .236 | .307 | .360 | .263 | .383 | .437 | .439 | .400 | .124 |
| Protect through 4.0 | .245 | .295 | .385 | .270 | .387 | .430 | .439 | .411 | .137 |
| Through 4.0 + half mic correction | .243 | .306 | .381 | .264 | .386 | .431 | .446 | .412 | .125 |

Values are absolute differences in score points. The shift columns compare matched reconstructions. The EARS columns share the same 37 long speakers with two different interventions. [Praat overlap-add](https://parselmouth.readthedocs.io/en/stable/examples/pitch_manipulation.html) is used only to generate test inputs. A synthetic change may itself alter perceived weight. The four error columns compare against continuous listener means. Heavy starts at 4.6 for reporting. The real mic column uses 86 long paired VCTK readings.

- With no protection, 13 of the 17 correctly recognized light readings moved heavier. Protection uses only the baseline estimate at inference. Cap the correction with a smooth tanh at ±0.4 and suppress positive movement until the chosen score, fading into the full correction over 0.65 points. At 3.4 this preserved the 17 but still moved eight of the 15 missed readings slightly heavier. The midpoint variant blocks more of those movements. With half the acoustic microphone correction, it moved four lighter, left 28 unchanged and recovered none of the 15 misses. Signed light bias moved from +.423 to +.414. The number of false light readings increased from 15 to 16. The 3× directional cost rose from .267 to .273.
- The paired 95% interval for overall error change on the midpoint plus mic experiment is −.0127 to +.0064. For pitch movement the differences were −.0627 [−.0727, −.0529] on development, −.0788 [−.0967, −.0616] on EARS WORLD and −.0224 [−.0360, −.0093] on EARS Praat. These 5,000 speaker resamples condition on the chosen variant and fixed votes. They cannot correct for repeated selection.
- The mic adjustment is the earlier acoustic-only channel correction, with no legacy score. It uses the same held-out folds during development. For the midpoint plus half mic variant, the 307 VCTK Thin rankings produced 39 microphone reversals versus 34 before. Seven versus nine had margins over .10 on both mics. None exceeded .25 on both. Among the historical 94 release-only wins, three were now right on both mics. None of the 28 pitch-opposed cases recovered. Across the 102 opposed pairs the total stayed at 7 correct on both. These comparisons repeat speakers and use speaker-level Thin ratings on other text.

## Tracking one person's attempts

Fit a linear difference on paired changes in each acoustic view. Use an arbitrary +0.6 target on deliberate steps and zero targets on pitch, resonance and channel changes. Penalize drift on the separate development interventions. Subtraction makes swapping the two attempts negate the result exactly. Never interpret the intermediate per-take value as an absolute score. All 54 settings were compared on the three teachers, holding each entire teacher out of their own fit. Sixteen retained the baseline direction counts. The lowest development loss combined half the 0.4.9 change with half a learned change in 86 phase and timing features. Use all three teachers for external checks. Neither the personal recordings nor DSFD were used to fit this estimator.

| Intended heavier direction | 0.4.9 subtraction | Tracker | Tracker + full pitch term |
|---|---:|---:|---:|
| Teachers, original | 10/12 | 10/12 | 9/12 |
| Teachers, virtual mic | 8/12 | 11/12 | 10/12 |
| Teachers, both correct | 8/12 | 10/12 | 9/12 |
| Both correct with a margin above .10 | 8/12 | 8/12 | 4/12 |
| DSFD, original | 3/3 | 3/3 | 3/3 |
| DSFD, virtual mic | 8/11 | 11/11 | 11/11 |
| Eight local contrasts × four devices | 29/32 | 29/32 | 18/32 |

The gain on both teacher paths came from one teacher. Six pairs had original pitch differences within two semitones, with 3/6 improving to 5/6 correct on both paths. No original deliberate pair had the intended heavier attempt higher by over two semitones. All three added DSFD virtual wins were different channel versions of the same vowel. One of the 12 simulated comparisons lacked periodic frames and stayed missing.

The tracker compresses the mean teacher step from .391 to .230. Matching the average step retrospectively with a factor of 1.696 brings the channel gap from .289 to .225 and the four-device range of the change from .637 to .588. At matched gain, the teacher pitch-step gap changes from .241 to .243. EARS proximity movement rises from .090 to .153 and Praat pitch movement from .287 to .325. Retain the tracker for direction experiments only. The gain factor never enters inference.

**Opposite directions.** Resynthesize every attempt with and without ±3 semitone edits. Push the intended heavier attempt up and the lighter one down. On this harder test the teacher results were 3/12 by subtraction, 2/12 with the tracker and 9/12 with a full pitch term. Among the ten actually separated by more than two semitones, results were 1, 1 and 7 respectively. Both tracker variants failed all three harder DSFD cases. The full term adds about .048 units per semitone as estimated from development shifts with the three-teacher fit. It badly damages the original large changes. Requiring agreement between the tracker and the full correction keeps all three original device mistakes and rejects 11 correct directions. Do not equate agreement with calibrated confidence.

## Data search and further validation

- [Berkeley VVD demonstrations](https://berkeley-speech-group.github.io/VersatileVoiceDataset/) and [description](https://arxiv.org/abs/2407.07235) supplied the previous 42 samples, with 12 intended changes across three teachers and two phrases.
- [Berkeley DSFD](https://berkeley-speech-group.github.io/DisentangledSourceFilterDataset/) was the closest new match. [Netzorg et al.](https://www.isca-archive.org/interspeech_2025/netzorg25_interspeech.pdf) describe one teacher producing 25 configurations across 45 minutes. We tested the 12 linked example files only, 1.41–3.20 seconds each. They include the same vowel and two phrases at low pitch and low resonance with both low and high intended weight. Actual pitch differed. We could not rule out teacher overlap with VVD. Neither intended settings, contact measurements nor ratings of other attributes establish independent perceived weight.
- [AVID](https://zenodo.org/records/10524873) supplied longer repeated speech from an existing archive. We scored 200 first-session paragraphs from 50 people, four effort levels per person, 22–61 seconds each. Agreement with increasing effort on both mic paths rose from 117/300 to 152/300. For 31 pairs with a contact occupancy change ≥.08 at the 35% trace threshold, direction agreed on both paths in 3 versus 10. At 50% the result was 3 versus 7 of 36. These physiological and effort checks are separate from weight accuracy.
- [Selene’s archive](https://selenearchive.github.io/) includes [heavy to light](https://clyp.it/ydistdix), [increasing weight at static pitch](https://clyp.it/1xsaw5bc) and [light weight at low pitch](https://clyp.it/q40drixj). These are teaching demonstrations needing usage clearance and segment review. We did not import them. [GTSinger](https://github.com/liangsw20/GTSinger) and [PMD-Singing](https://zenodo.org/records/7657058) provide leads for technique or phonation controls, with a different task and domain. We did not use them to train weight.
- The missing test is still independent listeners rating the exact same speaker changing weight on long speech. Prioritize naturally higher and heavier, lower and lighter, steady pitch with changed weight, and similar weight with changed pitch. Use spontaneous attempts as well as a shared sentence. Keep each take at least ten seconds where possible, randomize order, hide instructions and raw pitch, allow ties and collect independent weight judgments before showing model outputs. Separate all recordings of a person from selection.

## Local reproduction

From `tools/weight-bench`, prepare the [0.4.9 replays](../validate049/DISAGREEMENTS.md), private matched captures, teacher and AVID archives, earlier research Python environment, frozen models and probes. The ignored output folder is `obj/weight0410`. The fetch stage retrieves only the 12 public WAVs. The optional package below is for offline test resynthesis. All other stages run locally with the prepared data.

```powershell
python -B train0410/run410.py fetch
python -m pip install --target obj/weight0410/packages --disable-pip-version-check --no-deps --only-binary=:all: praat-parselmouth==0.4.7
python -B train0410/run410.py all
python -B train0410/run410.py check
python -B train0410/run410.py report
python -B train0410/run410.py compare first.wav second.wav
```

The check stage replays the transfer and tracking experiments, including teacher fits, on prepared data. Report regenerates the interactive plots and runs checks. Compare scores two full recordings without playback or personal calibration. Use the same person, words, position and mic. Positive differences indicate heavier. The tracking scale is uncalibrated. The tool reports short recordings as previews.
