# Vocal weight 0.4.5 research · five independent estimates

**Decision.** Keep separate estimates available for research. Keep the 0.4.4 blend as the speech benchmark and the 0.4.3 assisted method for changes. The new specialists help identify failure modes. No new method has demonstrated reliable coaching when size and weight change in opposite directions. Fullness stays internal. No change to the live app, calibration defaults or two-file tester.

## Which approaches worked?

All paired figures show **original / simulated microphone**, using the same votes for both. Higher rank correlation means better ordering. It is not a percentage of correct predictions. Each method used the same recordings. The fixed rule column uses no learned transformation. Separate experiments fit an affine conversion or a regularized linear model on training speakers only.

| Target and source | Fixed calculation | Independent networks, all inputs | Independent networks, focused inputs | Shared network | Larger shared network |
|---|---:|---:|---:|---:|---:|
| Thickness ratings, 130 [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) readings | .479 / .502 | .732 / .713 | .736 / .717 | .711 / .687 | .720 / .700 |
| Resonance size proxy, 516 [VTR-Formants](https://www.seas.ucla.edu/spapl/VTRFormants.html) sentences | .901 / .690 | .911 / .870 | .906 / .869 | .898 / .855 | .900 / .859 |
| Gender impression ratings, same 130 readings | .865 / .856 | .867 / .867 | .866 / .862 | .882 / .868 | .880 / .868 |
| Rated breathiness, 296 [PVQD](https://voicefoundation.org/health-science/videos-education/pvqd/) protocols | .719 / .583 | .752 / .707 | .747 / .709 | .745 / .713 | .745 / .710 |
| Contact proxy, 940 [PTDB-TUG](https://www.spsc.tugraz.at/databases-and-tools/ptdb-tug-pitch-tracking-database-from-graz-university-of-technology.html) sentences | .392 / .271 | .160 / .196 | .341 / .158 | −.189 / −.099 | −.054 / .009 |

Size uses the mean log ratio of reference frequencies (1,500, 2,500 and 3,500 Hz) to the median annotated F2, F3 and F4. The fixed calculation estimates them with an LP spectral envelope from the microphone. This acoustic proxy has no listener size labels. Contact uses the existing 35% threshold occupancy of selected synchronized laryngograph cycles from [contact_test.py](../contact_test.py). It cannot establish an anatomical open quotient. Breathiness averages each rater's sessions before pooling raters. Different corpora provide different targets. Only thickness and gender impression have joint ratings. Gender impression describes how the sample sounded to listeners and does not establish identity.

The fixed impression rule adds the size proxy to negative log2(F0 / 160 Hz). The fixed weight and contact rules both use the negative corrected H1–H2 contrast. The fixed breathiness proxy measures interharmonic energy relative to harmonic peaks. On the 20 PTDB speakers the fixed rule had a median **within-person** correlation of .449 / .179, versus .197 / .146 for the focused contact model. The drop across microphone conditions makes both too fragile for diagnosing an individual's technique.

## Does this improve weight feedback?

| Method | Broad range correct of 130 | Light found of 18 | Mean absolute error in seven-step points |
|---|---:|---:|---:|
| 0.3.2 historical ranges, converted continuous score | 50 / 50 | 6 / 8 | .669 / .665 |
| 0.4.3 acoustic | 96 / 99 | 7 / 8 | .453 / .442 |
| [0.4.4 equal blend](../train044/README.md) | 99 / 101 | 8 / 7 | .429 / .424 |
| 0.4.5 independent weight, all inputs | 93 / 99 | 2 / 3 | .448 / .456 |
| 0.4.5 independent weight, focused inputs | 95 / 96 | 3 / 4 | .447 / .452 |
| Shared network | 94 / 96 | 1 / 1 | .459 / .473 |
| Larger shared network | 88 / 96 | 1 / 2 | .457 / .466 |

The historical numbers come from the [0.4.3 report](../train043/RESULTS.md). Only 16 of the 130 rated speech samples last ten seconds or more. A common error is predicting middle when the sound is light. In particular, with the original fixed size estimate split at the sample median, the 0.4.4 blend found **0 of 4** lower-resonance light examples and **1 of 7** higher-resonance heavy examples. The other ten landed in the middle. These are exploratory subgroups, with estimated size and rated weight. The independent, shared and larger shared weight models all got the same 1/11. Splitting by the independent size network instead produced only eight such examples, with 0/8 correct for 0.4.4. Doubling or quadrupling the influence of unusual combinations in training did not resolve this failure.

The 0.4.4 kernel combining 0.4.3 and filtered source features scored 96 / 100. Adding predicted gender impression dropped that to 92 / 94. Adding all four intermediate predictions gave 92 / 95. Adding only the fixed harmonic contact rule gave 93 / 98. The stage using predicted gender or weight always excludes the outer test speakers and uses inner speaker holdouts for intermediate training scores. Size, breathiness and contact specialists fit on separate corpora.

For the other direction, a linear prediction of listener gender impression from estimated size and weight had mean error .719 / .638. Adding pitch reduced that to .603 / .600. Adding pitch variation, breathiness and contact brought it to .592 / .593. These observations cannot establish a universal hierarchy of cues.

## External check without refitting

On the separate [Munson and Dolquist dataset](https://osf.io/n3twm/), 240 rated sentences from 20 speakers lasted 1.73 to 6.27 seconds. We compare the difference in two listener response percentages averaged equally across listener groups. Other responses stay in the denominator. This checks gender impression only. It supplies no weight accuracy evidence.

| Method | Rank correlation | Median correlation within a speaker | Correct order of 522 large changes |
|---|---:|---:|---:|
| Pitch alone | .833 / .837 | .415 / .401 | 396 / 404 |
| Fixed pitch and size | .866 / .851 | .483 / .462 | 428 / 417 |
| Independent impression network | .901 / .898 | .629 / .577 | 452 / 432 |
| Focused impression network | .890 / .895 | .576 / .578 | 446 / 448 |
| Shared network | .899 / .907 | .580 / .612 | 449 / 455 |
| Larger shared network | .906 / .905 | .591 / .615 | 452 / 443 |

Large means at least 20 percentage points of difference in the response contrast. Pairs share speakers and sentences. On originals the independent model's advantage over the fixed rule is 4.6 percentage points on large changes (95% speaker bootstrap interval 0.4 to 8.5), 1.8 on all 1,312 non-tied changes (−1.7 to 5.5). Only 21 large changes compare the same text. These intervals use 10,000 resamples and omit selection and model-fitting uncertainty.

## Controlled changes and confidence

The 37 long [EARS](https://github.com/facebookresearch/ears_dataset) sources received 27 combinations of pitch (±5 semitones or unchanged), spectral-envelope scaling (0.90, 1.00 or 1.10) and high-frequency gain (−6, 0 or +6 dB). These 999 resyntheses have no listener weight ratings. Boosting upper frequencies tests signal sensitivity. Its perceptual effect is unknown.

- The independent size network tracked the intended resonance direction in 322/333 comparisons. The fixed size rule did so in 289/333.
- At fixed pitch, comparing raised resonances and boosted upper harmonics with lowered resonances and attenuated upper harmonics, the shared model followed the boost 14/111 times. The independent all-input model did so 38/111 and the focused network 54/111. The fixed harmonic rule followed the boost 105/111 times but moved substantially with pitch alone. Correcting its pitch and resonance sensitivity on 18 speakers reduced median pitch-only movement from 4.47 to 1.13 dB on the other 19, yet reduced tracking of the combined contrast from 54/57 to 40/57.
- Confidence trials compared three independently trained binary classifiers with one classifier for all three ranges. We assessed probabilities for the range selected by the 0.4.4 blend. With source features, the three classifiers assigned at least 90% to 25 / 23 predictions and got 20 / 16 right. Their multiclass Brier score was .465 / .442. One model gave .457 / .431 and the previous 0.4.4 probability method .402 / .384. Lower is better. Independent estimates alone do not justify displaying precise confidence.

## Local reproduction

Use the [prepared 0.4.4 environment](../train044/README.md) and local Voice-Analyzer-Dataset. Each fold keeps both paths for every person together. The main comparison averages ten five-fold partitions and three random initializations per fit. First train five independent networks on the same 279 inputs (160 and 64 hidden units, 55,169 parameters each), then train separate networks on subsets. Shared models use the same inputs, masked losses on available targets and either 160 and 64 hidden units (55,429 parameters) or 496 and 216 (247,317 parameters). All use paired-channel consistency. Independent models standardize on their own training corpus. Shared models pool training statistics across corpora, so the comparisons include that difference. These trials prioritize accuracy. No quantization or runtime tuning was applied.

Run from tools/weight-bench on the research PC. Keep source audio, intermediate scores and checkpoints local under the existing dataset paths and ignored obj folder. Use a fresh cache when changing extraction or data. No private practice recordings enter the experiments.

    $env:PYTHONPATH="$pwd/train045;$pwd/train044;$pwd/obj/weight043/packages;$pwd/obj/kit-build/WeightLab/runtime/packages;$pwd;$pwd/obj/arrow"
    $env:OPENBLAS_NUM_THREADS='1'
    $env:MKL_NUM_THREADS='1'
    $env:OMP_NUM_THREADS='1'
    foreach ($stage in 'prepare45','data45','net45','stack45','factorial','challenge45','balance45','confidence45','transfer45','verify45') {
        python -B -u "train045/$stage.py"
        if ($LASTEXITCODE) { throw "Stage $stage failed" }
    }

Read obj/weight045/networks.csv, rules.csv, stack.csv, discordant.csv, balance.csv, factorial.csv, confidence.csv and transfer-intervals.csv. The trained full-data copies are for external transfer and virtual controls only. Never count them as held-out predictions on their training corpora.
