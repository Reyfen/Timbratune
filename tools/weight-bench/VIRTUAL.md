# Microphone calibration and large voice changes

[Open the silent virtual lab](virtual.html) to try the simulated calibration or skip it. All 112 scenarios use prerecorded aggregate test results. There is no hardware access or audio playback. This is a research prototype outside the app.

## What should happen during practice?

Offer a mic check by default with a visible skip. Capture a moment of quiet and a few short words at any comfortable pitch. Accept fragments across pauses. Use them to check level, clipping, noise and the amount of periodic speech. Never use a learner's first voice or running average as a target. A mic check can pass even if the user's attempts change dramatically.

A successful check alone cannot determine the microphone frequency response. In the first session keep the original measurement scale. A separate, optional two-recording playback check can bridge **relative** differences between inputs if the same speaker, output settings, position and room can be retained. Without that reference, compare within one input. After an unverified route change keep analysis available and mark comparisons as uncertain.

For weight, show a provisional trend and distinguish three outcomes. A well-supported reversal is actionable. A plausible overshoot needs more evidence. If speech or input conditions differ too much, say why and offer a retry. Suggested practice copy:

- “Pitch moved up. The weight estimate is still uncertain. Try the same short phrase again.”
- “The input clipped. Move the mic back a little or reduce input gain.”
- “The microphone changed. Compare two attempts on this mic for a clearer result.”

These examples avoid diagnosing vocal technique from an audio artifact. No target is inferred from gender or past attempts. A sharp turn between attempts should start a new comparison segment. The experiments below do not validate a live turn detector.

## Calibration tests

[Mic check code](mic_check.py) and [virtual results](virtual-mics.txt). The check accepted all eight Rainbow USB clips with a median of four 250 ms fragments and a maximum of six. It accumulates 25 accepted 20 ms frame steps. It needs no long vowel, pitch target or glide. The clips came from connected speech with a simulated quiet floor. This is a feasibility test on three people, not a population success rate. Skip returns no profile. The check rejected quiet-only, very faint, clipped and excessively noisy fixtures.

A sweep heard through a microphone contains the playback system, room, recording device and processing together. The [TI measurement primer](https://www.ti.com/lit/an/slaa641/slaa641.pdf) explains why measurement geometry and reference equipment matter. I simulated three illustrative speaker curves, four alternative microphone curves, eight reflection patterns and eight real voice inputs. A transparent reference path leaves the original USB recording intact. Every combination reuses an underlying take. These are sensitivity tests, not independent samples of commercial hardware.

| Wide contrast error relative to original recording | Median | 90th percentile |
|---|---:|---:|
| Skip, after changing mics | 4.11 dB | 4.48 dB |
| Assume playback is flat | 0.74 | 7.83 |
| Matched playback, same position | 0.24 | 0.69 |
| Position changed without detection | 0.54 | 1.41 |
| Output changed without detection | 7.14 | 8.00 |

The phone-like speaker alone had 7.50 dB median error when assumed flat. The paired method subtracts the two measured log responses before applying an offset to the score. It leaves the waveform and pitch analysis alone. The room and speaker cancel especially well in this ideal linear simulation. Real acoustic paths, nonlinear processing, a moving mouth and hardware changes can invalidate that assumption. In particular, two different built-in speakers cannot be treated as the same source.

The probe uses two virtual log sweeps at different levels. The first detector accepted a severe band dropout, so I added a neighboring-band discontinuity check. Tests now reject muted, heavily suppressed, noisy, clipped, gain-changing and notched captures. Known mismatched setups bypass correction. This is a finite fault suite, not a guarantee of detecting all echo cancellation or automatic gain changes.

## Pitch, apparent size and direction

[Factorial experiment](directions.txt). WORLD generated 2,889 outputs from 107 EARS speakers, with 2,876 measurable. Three pitch settings (−9, 0, +9 semitones, clipped to 65–500 Hz), three spectral envelope scales (0.84, 1, 1.19) and three upper-frequency changes (−8, 0, +8 dB) were crossed independently. Envelope warping is a proxy for size. The imposed high-frequency change is a known perturbation, not listener-rated weight. Its sign must not be used to assign a gender or a coaching verdict.

I compared the prior multi-band contrast, a 13-band difference model called wide, narrower models, and 60 randomized regression trees. Difference training subtracts the mean of synthesized variations of the same utterance **during training only**. It learns no new baseline from user attempts. Speakers 1–48 supplied fit data and 49–70 supplied a scale for evaluating movement. Results below are from speakers 71–107. These groups recur in follow-up experiments, so follow-up results are exploratory.

| Simultaneous large pitch and envelope shifts | Previous contrast | Wide | Trees |
|---|---:|---:|---:|
| Correct sign with an imposed change, 290 measurable cases | 94.5% | 98.3% | 98.6% |
| Movement >1.5 times the development response | 18.3% | 3.8% | 9.3% |
| Movement above half a step without a filter change, 147 measurable cases | 38.1% | 10.9% | 21.8% |

Wide was a useful compromise. In the previous held-out singer test its large-mode ordering fell to 91.3% from 97.3%. Its median response to injected high bursts increased from 0.10 to 1.04 dB. It should not replace the live engine on these results.

## Interrupted attempts and overshooting

[Attempts](attempts.txt) use 37 voices. Pitch wanders around 95 or 345 Hz with a mid-phrase reversal, the envelope scales by 0.82 or 1.21 and the voice is interrupted every 600 ms after about 390 ms of sound. The test filter differs from training. Seven changes from −14 to +14 dB include both directions and zero. The same source recording is a best case, much easier than repeating words naturally.

With a 4 dB alert threshold, an input change without calibration generated alerts in 52.7% of the 74 zero-change repeated-source cases. Matched virtual playback reduced that to 4.1%. It detected the direction of an 8 dB change in 87.1% of 147 measurable cases. With different text, the corresponding zero-change alert rate was **43.2%**. Real speech may change between phrases even with no added filtering. The test measures ambiguity, not listener-confirmed false positives.

[Overshoot trials](overshoot.txt) used a target of ±8 dB, a 4 dB tolerance and a 14 dB overshoot. Fitting the score's response on 22 separate development speakers recovered more overshoots, at the cost of more mistaken warnings. The guarded version requires the estimate to exceed the limit by the 90th percentile of absolute development error. It is an empirical margin, not a calibrated probability.

| Repeated source after virtual calibration | Detected overshoots | Mistaken warnings at target |
|---|---:|---:|
| Raw | 63 / 147 | 2 / 147 |
| Rescaled | 111 / 147 | 6 / 147 |
| Guarded | 29 / 147 | 0 / 147 |

For different words even the rescaled model warned on 36 of 148 on-target trials. The guarded rule caught only 8 of 148 overshoots. A precise “too far” cue is premature.

## Evidence length

[Cross-text results](practice.txt) use six additional excerpts per speaker, real speech filtered directly, and a different passage as the reference. I tested three additional fits that penalize ordinary differences between passages. Thresholds use the 90th percentile of unfiltered differences on the development speakers for each duration. The wide model detected the correct direction of an injected 8 dB change in 22.5%, 64.0% and 82.4% of measurable comparisons after 2, 4 and 8 seconds respectively. The 8-second version alerted on 11.7% of unfiltered pairs. The words model reached 84.5% and 9.9% respectively. These are excerpt durations with natural pauses, not required sustained notes. No fixed wait time has been validated for live coaching.

The new fits still have weak pitch-adjusted associations with [human thickness ratings](PERCEPTION.md) across 130 different speakers (−0.061 to −0.092). Improved spectral sensitivity does not establish improved perception. The next decisive validation is listener agreement on repeated attempts within one person.

## Reproduction

Use the local data and environment from [PERCEPTION.md](PERCEPTION.md) and scikit-learn. All scripts here operate on arrays and files. None opens a physical audio device. Run in this directory:

    $env:OPENBLAS_NUM_THREADS=1
    python -B swings.py
    python -B directions.py
    python -B virtual_mics.py
    python -B attempts.py
    python -B overshoot.py
    python -B practice.py
    python -B virtual_lab.py

Generated trial data are in ignored obj/ files. If changing synthesis, regenerate the corresponding cached attempts.csv, attempts_dev.csv and phrases.csv. EARS and VMD remain research-only. The viewer contains aggregate counts and statistics only.
