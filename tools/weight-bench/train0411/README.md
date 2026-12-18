# TimbraTune 0.4.11 · Can we spot the light voices that look medium?

[Open the local interactive review](../obj/weight0411/index.html) · [Study plan](PLAN.md) · [Saved choices](choices.csv) · [0.4.10](../train0410/README.md)

**Decision**  Keep the 0.4.10 tracker as the reference. The new corrections improved some pitch edits and light readings, but they cost accuracy on other voices and increased microphone sensitivity. This is offline research. The app, calibration defaults, original listener ratings and five existing exclusions are unchanged.

## Can I tell by eye?

I couldn't reliably identify the lighter voice. The 0.4.10 protected score put both members of each pair in medium, at most 0.05 points apart. One was light according to listeners. I saved my choices in commit `1de0824` before scoring.

| Pick the lighter voice | Original | Simulated mic |
| --- | ---: | ---: |
| My first choice from a spectrogram excerpt | 4/7 | 4/8 |
| My revised choice with pitch at 160 Hz and corrected harmonics | 5/7 | 5/8 |
| Always choose higher pitch | 5/7 | 5/8 |
| Choose the slightly lower model score | 6/7 | 5/8 |

The simulated pairs were matched separately. Some speakers recur. The original random draw put every light example on the right, which weakens that test. The review rebalances left and right and remaps my saved choices. The second pass reused the pairs, and full-length plots were added later. These are all views of the same experiment.

**Start with N7.** This is the only selected pair with both recordings at least ten seconds long. Pitch differed by 0.072 semitones. The model gave 3.865 and 3.868. The four-vote listener means were 4.50 and 3.25. I got it wrong on the first pass and right with the extra information. Across the review, omitting any one vote from each side kept both labels intact in only one pair per condition. The relative ordering survived in five pairs per condition. A disputed boundary alone gives little evidence of a bad label.

## What survives a different microphone?

After the reveal, the lighter voice had a steeper decline across corrected harmonics in all seven selected original pairs. Its first harmonic relative to frame level (H1) was stronger in six. Those are retrospective observations.

- Expanding to all 35 original pairings gave seven light speakers and 25 medium partners. Giving each light speaker equal influence, relative H1 ordered them correctly **79%** of the time on originals, **56%** through the standard simulation and **46%** under strong degradation. The partners stayed fixed here.
- Matching voiced frames on pitch, three resonance peaks and level left 24 pairings with at least five matches. All six remaining light speakers had stronger H1, with a median difference of only 0.096 dB. Requiring ten matches reduced agreement to four of six.
- All 1,250 model readings were available. One headset simulation had insufficient stable frames for a separate spectral diagnostic. It fell outside the 35 pairs.

## Absolute weight on listener-rated speech

These are four-vote LibriTTS-VI thick–thin ratings oriented so that 1 is lightest and 7 is heaviest. They approximate perceived weight. We retained 125 speakers, including 16 light voices. Only 14 recordings reached ten seconds, two of them light. We held speakers out of their own fit but have used this panel repeatedly for development. The summaries count light below 3.4 and heavy from 4.6. Fits and errors use continuous values.

On the original and standard simulation together, none of 180 pitch-correction variants recovered any of the 15 missed light readings. A separate 12-variant harmonic pilot gave the following results. Each speaker contributes twice.

| Estimate | Light MAE | Missed light / 32 | False light / 218 | MAE at least 10 s |
| --- | ---: | ---: | ---: | ---: |
| 0.4.10 protected | 0.431 | 15 | 16 | 0.412 |
| First harmonic, 0.36 | 0.371 | 14 | 20 | 0.432 |
| Spectral slope, 0.36 | 0.380 | 11 | 20 | 0.438 |
| Four cues, 0.24 | 0.397 | 12 | 18 | 0.420 |

The four-cue rule recovered three missed readings from two people. The best average light error and the fewest light misses came from different rules. Mean absolute error (MAE) is in listener points.

### Eight additional simulated conditions

Mild and strong degradation, close placement, pops, clipping, headset, room and automatic gain give 1,000 repeated readings of the same 125 speakers. Several conditions have been used in prior microphone research.

| Result | 0.4.10 protected | First harmonic, 0.36 |
| --- | ---: | ---: |
| Light MAE | 0.4500 | 0.3795 |
| Medium MAE | 0.3768 | 0.4023 |
| Heavy MAE | 0.4675 | 0.4811 |
| Overall MAE | 0.4130 | 0.4227 |
| MAE at least 10 s | 0.4979 | 0.5271 |
| Missed light / 128 | 58 | 47 |
| False light / 872 | 79 | 93 |
| Errors over one point / 1,000 | 36 | 45 |
| Mean movement from original | 0.1518 | 0.1625 |

A score-only control lowered scores near 3.65, matching the average downward movement separately on each path. It reached 0.3985 light MAE. That accounts for about 73% of the improvement. The acoustic rule gained a further 0.0190 points over this control, with a paired speaker bootstrap 95% interval of 0.0017 to 0.0393 points. The interval holds the chosen rule and listener means fixed. It omits selection uncertainty and disagreement between listeners.

## Tracking one person's change

We tried 60 adaptive pitch adjustments and 60 direct change corrections. None passed all planned checks. Fifteen follow-ups tested when to trust the correction. The first-harmonic rule accepts a proposed change to the tracker only if the shift agrees with H1 after allowing for pitch. After seeing failures at large pitch differences, we also tried fading out the correction between three and six measured semitones. It returns fully to the tracker at six. Swapping the two inputs reverses the estimate.

| Correct directions | Original / 12 | Simulated / 12 | Both / 12 | Clear on both / 12 | Devices / 32 | Praat / 12 | Rubber Band / 12 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.4.10 tracker | 10 | 11 | 10 | 8 | 29 | 2 | 5 |
| Fixed pitch correction | 9 | 10 | 9 | 4 | 18 | 9 | 9 |
| Adaptive change | 9 | 11 | 9 | 5 | 24 | 9 | 8 |
| Four cues | 10 | 11 | 10 | 7 | 24 | 7 | 7 |
| First harmonic | 10 | 11 | 10 | 7 | 24 | 8 | 8 |
| First harmonic, tapered | 10 | 11 | 10 | 8 | 28 | 4 | 6 |
| Four raw cues, tapered | 10 | 11 | 10 | 8 | 29 | 3 | 5 |

Three teachers each attempted two steps on two phrases. We held out an entire teacher at a time. Clear means greater than 0.10 on both paths. Devices repeat eight intended changes by one person on four microphones. Praat and Rubber Band raised the intended heavier take and lowered the lighter one by 3 and 2.5 semitones per take respectively. Editing might change perceived weight too. These are intended directions without independent ratings of the edited takes.

At equal average response to the teacher changes, the mean gap across 86 real VCTK microphone pairs increased from 0.085 for the tracker to 0.089 for the first-harmonic rule and 0.088 after tapering. Mean range across the four devices increased from 0.346 to 0.392 and 0.381. The rescaling is only for comparing sensitivity. The tracker estimates signed changes in its own units. Agreement between models is insufficient to assign confidence.

**Next evidence needed**  Collect independent ratings of naturally higher and heavier, and lower and lighter, attempts by the same speakers on matched text. Prioritize takes of at least ten seconds captured on multiple microphones. Freeze the candidate before evaluating the new speakers.

## Reproduce locally

From `tools/weight-bench` in the existing research environment, choose one command.

```powershell
python -B train0411/run411.py all
python -B train0411/run411.py analyze
python -B train0411/run411.py report
python -B train0411/run411.py check
python -B train0411/run411.py compare earlier.wav later.wav
```

- `all` verifies the frozen inputs, reuses or builds local feature and image caches, then runs the analysis, report and checks. It does not collect new choices.
- `analyze` starts with staged caches. `report` rebuilds the interactive HTML from existing results and checks it. `check` verifies the scores, archived choices, 60 images, tracking counts and review interactions using Python and Node.
- `compare` prints absolute estimates and separate change estimates. Use the same person, words, microphone and position. Positive means heavier. It skips calibration and flags short recordings. Neither recording updates the model.

The commands depend on the existing bench Python packages, Node, FFmpeg with Rubber Band support, earlier frozen archives through 0.4.10, local LibriTTS-VI data, teacher and device recordings, and cached EARS, VCTK, DSFD and AVID inputs. A clean checkout alone lacks these files. Audio, private captures, caches and generated reports stay local. Keep `obj/weight0411/index.html` beside its `blind` directory and CSVs. The [restart note](RESUME.md) records the historical state and manual environment.
