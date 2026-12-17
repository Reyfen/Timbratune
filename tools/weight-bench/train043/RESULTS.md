# Vocal weight 0.4.3 · offline research results

**Keep the relative comparison as a research tool. Do not ship the absolute ranges yet.** The new estimate avoids many large reversals and is much less sensitive to simulated proximity and pops. Its main failure matters for practice. A genuinely light voice can still get a middle score on every microphone. The tester should never encourage a person to push further on that evidence.

[Local tester and reproduction](README.md) · [Earlier accuracy work](../ACCURACY.md) · [0.4.2 experiment](../WEIGHTLAB.md)

All paired numbers below list **original / simulated microphone**, in that order. The original is the available recording, with its own acoustics. The simulation changes frequency response, room sound and noise at 20 dB SNR. It reuses the original votes. The different paths test robustness, with no second set of human judgments.

## How often was the speech range right?

The [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) sample contains 130 readings by different speakers with four ratings each. We use only manual thick–thin ratings, as distinguished from inferred annotations in the [dataset paper](https://www.isca-archive.org/interspeech_2026/ohmura26_interspeech.pdf). This is a proxy for perceived weight. There is no ground truth here for gender perception, open quotient, technique or what the speaker intended.

| Version | Correct of 130 | Light ↔ heavy | Invalid | Light found of 18 | False light of 112 | Correct ≥10 s of 16 | Range changes between paths |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0.3.2 release | 50 / 50 | 16 / 16 | 1 / 3 | 6 / 8 | 28 / 47 | 9 / 3 | 61 |
| 0.4.0 earlier engine | 46 / 45 | 18 / 21 | 1 / 3 | 5 / 10 | 30 / 56 | 8 / 3 | 60 |
| 0.4.2 student | 88 / 84 | 1 / 1 | 0 / 0 | 0 / 0 | 1 / 1 | 11 / 9 | 18 |
| **0.4.3 acoustic** | **96 / 99** | **0 / 0** | **0 / 0** | **7 / 8** | **5 / 5** | **12 / 13** | **11** |

0.4.1 compares attempts and has no standalone range. We reversed the seven-step speech scale using (7 − vote) / 6, averaged the four answers, then applied provisional boundaries at 0.30, 0.40, 0.60 and 0.70. The three broad ranges collapse the two light bands and the two heavy bands. We approximate the historical ranges with raw thresholds 10 and 12.5. Values outside [0,20) count as failures in their own category. An invalid result counts as a change if only one path is invalid.

- 0.4.3 gets **59 / 61 of 74 middle** and **30 / 30 of 38 heavy**. It finds **0 / 0 of five very light** in the exact very light band. Only two long readings are light. It gets **0 / 1** of those two in the broad light range. That small sample makes a reliable long-speech claim impossible.
- On all five bands, 0.4.3 gets 80 / 83 exactly right and misses by two or more bands on 4 / 3. The 0.4.2 student gets 76 / 74 exactly right and misses by two or more on 17 / 16.
- On 74 readings that keep their range when any single vote is removed, 0.4.3 gets 57 / 57 right, including 6 / 6 of 13 stable light examples.
- Gains in broad accuracy over 0.3.2 are 35.4 percentage points on originals (95% interval 24.6 to 46.2) and 37.7 on simulated audio (26.9 to 48.5). Against the 0.4.2 student the gains are 6.2 (−3.1 to 15.4) and 11.5 (3.1 to 20.0). The first comparison with the student remains inconclusive.

## How far off are the scores?

Absolute errors in points on the seven-step speech scale. For this table only, we give 0.3.2 and 0.4.0 a separate increasing linear conversion for each channel condition, learned from the other four speaker folds. This gives them access to the channel type. It leaves the original range comparison above unchanged.

| Method | Mean | Median | 90th percentile | 95th percentile | More than one point off |
|---|---:|---:|---:|---:|---:|
| 0.3.2 with conversion | 0.669 / 0.665 | 0.540 / 0.470 | 1.478 / 1.530 | 1.745 / 1.740 | 31 / 27 |
| 0.4.0 with conversion | 0.680 / 0.679 | 0.549 / 0.534 | 1.557 / 1.571 | 1.755 / 1.750 | 31 / 31 |
| 0.4.2 student | 0.551 / 0.562 | 0.417 / 0.443 | 1.187 / 1.143 | 1.353 / 1.383 | 19 / 19 |
| **0.4.3 acoustic** | **0.453 / 0.442** | **0.362 / 0.380** | **0.896 / 0.920** | **1.093 / 1.046** | **10 / 8** |

The 90th percentile means nine in ten observed errors were within about 0.9 points for 0.4.3. The worst errors were 1.54 / 1.41 points. These are sample summaries. They cannot promise an individual margin. A single listener differed from the other three listeners' average by 0.795 points on average across 520 votes. This measures disagreement, with a different target from the four-vote mean used to score models.

Distance from a range boundary was a poor confidence score. Original predictions within 0.2 listener points of a boundary were right on 32/47. At 0.2 to under 0.4 points it was 31/38. At 0.4 or more it was 33/45. The simulated counts were 34/46, 27/36 and 38/48. A confident-looking middle score can obscure a real miss.

## Which attempt sounds heavier?

The [SDVED-TDA recordings](https://github.com/NYCU-Perceptual-Signal-Processing-Lab/APSIPA_2026) give 22 singers with six songs each. Of 330 within-singer pairs, six tied on thickness. A large difference means at least one listener point on the ten-step scale. There are 76 such pairs from 16 singers.

| Method | Correct direction of 324 | Large reversals of 76 ↓ | Correct when pitch suggests the wrong direction of 34 |
|---|---:|---:|---:|
| 0.3.2 | 178 / 160 | 35 / 34 | 8 / 11 |
| 0.4.0 | 180 / 171 | 33 / 30 | 11 / 13 |
| 0.4.1 relative | 201 / 189 | 23 / 22 | 18 / 20 |
| 0.4.2 perceptual | 184 / 179 | 22 / 19 | 24 / 23 |
| **0.4.3 assisted** | **202 / 183** | **14 / 16** | **29 / 31** |

These rows force a decision. The 0.4.3 neural fits and 0.4.1 scale calibration exclude the singer and both songs being tested. The earlier 0.4.2 benchmark withheld the singer only. The distinction matters. Averaging other singers' ratings for those song titles without hearing the test audio already gives 23 large reversals. These are **singing** comparisons. Transfer to subtle changes in ordinary speech remains unproven.

- Large reversals fell 60% / 53% from 0.3.2. The corresponding accuracy gains were 27.6 points (95% interval 9.4 to 45.5) and 23.7 (7.6 to 40.7). Across all 324 comparisons, the gains were 7.4 (−1.5 to 16.7) and 7.1 (−1.5 to 15.8). On small differences alone 0.4.3 gets 140 / 123 of 248 right, near chance on the simulation.
- Mean absolute error in the signed change, including all six ties, was 0.638 / 0.640 for scaled 0.3.2, 0.600 / 0.615 for 0.4.1 and 0.586 / 0.601 for 0.4.3. For large changes it was 1.353 / 1.346, 1.271 / 1.278 and 1.159 / 1.169 respectively. The largest gains are in direction. The predicted size of big changes still needs work.
- Using the separately rated thin descriptor in reverse, large reversals fell from 38 / 43 to 25 / 32 of 90. Both descriptors agreed on 37 large pairs. Errors there fell from 18 / 18 to 6 / 9. Retraining on thin alone or combining both labels did not consistently improve the primary result.

### What the tester actually tells a learner

It reports a tentative direction when 0.4.1 and the neural estimate agree, their mean magnitude reaches 0.20 listener points and a separately trained pitch-controlled head supports that direction by at least 0.10. These are provisional cutoffs with low coverage.

| Outcome | Original | Simulated |
|---|---:|---:|
| Right among suggestions | 47/54 (87%) | 49/68 (72%) |
| Wrong suggestions | 7 | 19 |
| Uncertain of 324 | 270 | 256 |
| Large pairs receiving suggestions | 20/76 | 16/76 |
| Large suggestions in the wrong direction | 0/20 | 0/16 |

The small number of suggestions prevents a safety guarantee. Without the cutoffs, when the first two methods agree they are right 116/160 and 123/194. When they disagree the average is right 86/164 and 60/130. Uncertainty should never be interpreted as a failed attempt or a reason to exert more effort.

## Separating pitch, words and microphones

**Different readers at similar pitch.** We compared all pairs of readers with a gap of at least one speech rating point. Every pair was scored by the same model with both readers held out together. Across 31 five-way partitions each pair is held out together at least six times. Speakers recur across pairs, so the pair counts are highly dependent.

| Correct order | Within one semitone, 299 pairs | Pitch points the wrong way, 331 pairs | Pitch points the right way, 3,187 pairs |
|---|---:|---:|---:|
| 0.3.2 | 128 / 102 | 106 / 85 | 2,040 / 2,109 |
| 0.4.0 | 121 / 91 | 109 / 88 | 1,797 / 1,842 |
| 0.4.3 acoustic | 226 / 233 | 161 / 185 | 3,123 / 3,107 |
| Plus pitch consistency | 233 / 242 | 187 / 192 | 3,079 / 3,085 |
| Plus extra loss on pitch counterexamples | 238 / 243 | 224 / 240 | 3,024 / 3,026 |

The last two columns require pitch differences over one semitone. The last row improves difficult comparisons but finds only 3 / 4 of 18 light voices in this partition scheme. Adding it as a further condition for advice reduces simulated mic alerts from 6 to 2 of 37 but cuts correct singing suggestions from 47 / 49 to 31 / 26. It stays out of the tester.

**Virtual interventions.** We applied ten conditions per reader to 37 [EARS](https://github.com/facebookresearch/ears_dataset) speakers. Every recording lasted at least ten seconds. These controls have no human weight labels. A change means sensitivity, and does not by itself establish an error.

| Change to the input | 0.3.2 range changes of 37 | 0.4.3 acoustic changes | 0.4.3 tentative directions |
|---|---:|---:|---:|
| Different words | 10 | 3 | 4 |
| Simulated channel | 14 | 5 | 6 |
| Bass boost up to 9 dB | 16 | 1 | 0 |
| Synthetic air bursts | 5 | 0 | 0 |
| Pitch up five semitones | 8 | 11 | 5 |
| Pitch down five semitones | 10 | 2 | 3 |

Pitch interventions use the unshifted vocoder output as the reference. They keep the estimated envelope and aperiodicity fixed. The pitch-consistency penalty reduced upward shifts from 11 to 5 range changes, with 95 original ranges correct and six light hits. Bass boost and bursts approximate specific artifacts. They do not model every microphone or real plosive. No physical speaker calibration took place.

## What was trained and what remains

- The speech estimator combines three kernels on 22 measurements from 0.4.0, 160 Mel summaries and 192 CAM++ features. Each kernel mixes a linear term (70%) with a Gaussian term (30%). Ridge regression increases the influence of rare ranges and penalizes differences across microphones. The benchmark averages ten five-fold speaker splits. Each fit uses four training folds. The previous student used three training folds plus one validation fold. These are method-level comparisons.
- The relative estimator averages 0.4.1 and a network using the three feature groups plus early frozen [WavLM Base Plus](https://huggingface.co/microsoft/wavlm-base-plus) states. Its prediction head has widths 1,910 → 96 → 32 → 1. The check uses the initial representation and a pitch-consistency loss. The 94,381,936 frozen parameters are for offline experiments. External pretraining overlap is unknown. The local tester fits speech on all rated examples and averages available network checkpoints for new files. Its predictions on training material cannot substitute for the held-out tables.
- A temporal attention network and a shared convolutional network found zero of 18 original light voices. More permissive decisions found 12, at a cost of 19 false light calls and only 77 correct ranges. The richer neural model alone went from 15 / 16 large reversals to 23 / 27 on retraining with new partitions. A five-branch blend reached 209 / 192 correct directions but 14 / 20 large reversals. These tradeoffs motivated prioritizing the current blend.
- The 32 private captures were outside supervised training and normalization. Intended contrasts are weak checks with repeated recordings across four devices. They cannot establish accuracy. A paired offset from other 12-second samples helped one network and worsened the speech estimator. The tester currently applies no personal correction. Future calibration should be optional, keep the skip path and estimate the channel without treating starting voice as a goal.
- The prior 0.4.2 run took 362.733 seconds on the other PC plus 58.562 locally, **421.295 seconds combined**. This 0.4.3 audit covers **4,360 fits and 3,138.1 summed job seconds** on one PC. These include repeated seeds, partitions, 480 reference fits and 2,400 song-holdout fits. Timing excludes feature preparation, the separate closed-form regressions, discarded runs and reporting. Overlapping job durations differ from wall time.
- The 95% intervals use 10,000 paired resamples of speakers or singers. They omit uncertainty from model selection, training and reuse of the benchmark. The next decisive test needs independent, blinded ratings of long spoken attempts by the same people, especially light and very light speech at overlapping pitches, with different words and paired microphones. Preserve a completely unseen set before picking thresholds. Until then, keep the full-recording tool experimental and leave the live engine unchanged.
