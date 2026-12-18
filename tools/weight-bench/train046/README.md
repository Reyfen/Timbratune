# TimbraTune 0.4.6 · Offline weight experiments

**Keep 0.4.4 as the ordinary speech benchmark. Keep the four-expert 0.4.6 estimate for testing difficult recording conditions.** For comparisons between takes, test the assisted pair blend separately. The biggest remaining risk is telling a person who already sounds light to go lighter. Avoid automatic practice recommendations from these scores. No production code, calibration settings or audio hardware changed.

[Local interactive report after running the bench](../obj/weight046/report.html) · [File tester](CHECK46.cmd) · [Previous study](../train045/README.md)

[Light voice investigation](LIGHT.md) · [Six 5 × 5 matrices](../obj/weight046/light-study/six-matrices.html) · [Spectrograms and boundary tests](../obj/weight046/light-study/index.html)

## Reading the results

Each pair of numbers below gives **original / simulated microphone**. The first path preserves source acoustics. The second adds coloration, reflections and 20 dB signal-to-noise ratio. Every version is compared against the same votes. These tests ask whether an estimate of the original voice survives the channel. Measuring how listeners hear the degraded audio itself would require new votes.

For absolute weight, use the four human thickness ratings per [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) sample. Reverse the scale so higher means heavier, then average the votes. The working boundaries are 3.4 and 4.6 on the 1–7 scale. There are **18 light, 74 middle and 38 heavy** readings by 130 different speakers. Sixteen last at least ten seconds, including only two light readings. There are five readings below 2.8. This sample is too small to validate five ranges or estimate performance on long light attempts precisely. Automated ratings elsewhere in the corpus provide no independent human targets. The old engines retain the benchmark's 10 and 12.5 boundaries on their own scale. Invalid estimates count as misses.

| Estimator | Right /130 | Light found /18 | False light /112 | Light ↔ heavy | Long right /16 | Mean absolute error |
|---|---:|---:|---:|---:|---:|---:|
| 0.3.2 release | 50 / 50 | 6 / 8 | 28 / 47 | 16 / 16 | 9 / 3 | — |
| 0.4.0 development | 46 / 45 | 5 / 10 | 30 / 56 | 18 / 21 | 8 / 3 | — |
| 0.4.4 stored blend | 99 / 101 | 8 / 7 | 2 / 2 | 0 / 0 | 12 / 13 | .429 / .424 |
| 0.4.4 CPU refit | 98 / 101 | 7 / 7 | 3 / 2 | 0 / 0 | 12 / 13 | .430 / .424 |
| 0.4.6 four experts | 97 / 101 | 7 / 7 | 3 / 2 | 0 / 0 | 12 / 13 | .439 / .424 |
| 0.4.6 residual with pair loss | 95 / 96 | 4 / 2 | 2 / 2 | 1 / 0 | 11 / 12 | .490 / .512 |

0.3.2 is the release. 0.4.0 is the earlier development engine. 0.4.1 onward refer to research experiments. The stored 0.4.4 run and its matched CPU refit use the same design with different dropout draws. Use the refit for comparisons on new channel simulations. Each reader stays outside the model used to evaluate them. Scores averaged across ten repeated partitions still describe the same 130 people.

## Why room acoustics matter

The 0.4.4 estimate averages a kernel regressor using acoustic features and CAM++ with a small network using simplified harmonic features. The 0.4.6 detector chooses a pair trained on general audio, restricted bandwidth, synthetic reverberation or measured reverberation. It only sees features of the current clip. Each training fold fits its own detector, feature scaling and four pairs of estimators. There is no room identifier at inference.

We used the [Traer and McDermott impulse response survey](https://mcdermottlab.mit.edu/Reverb/IR_Survey.html). First, two distinct responses were assigned to each reader. Their responses were absent from training whenever the reader was held out. The original, three-expert and four-expert models got 159, 179 and 188 of 260 trials right. For long readings the four-expert result actually fell from 27 to 24 of 32. The 95% resampling interval for the overall four-expert gain over the refit was +4.6 to +17.7 percentage points.

We fixed the four-expert method and then crossed ten other responses with all 130 voices. We resampled both readers and responses 10,000 times. The gain was **15.1 percentage points** with a descriptive 95% interval of **6.6 to 24.5**. There were 291 corrections and 95 newly wrong readings. These are new environments with repeated speakers, so a separate speech corpus is still needed.

| Ten reserved environments | Right /1,300 | Light /180 | False light | Light ↔ heavy | Long /160 | MAE |
|---|---:|---:|---:|---:|---:|---:|
| 0.3.2 | 316 | 95 | 719 | 256 | 33 | — |
| 0.4.0 | 315 | 101 | 687 | 243 | 38 | — |
| 0.4.4 refit | 747 | 6 | 4 | 27 | 113 | .619 |
| 0.4.6 four experts | 943 | 39 | 21 | 0 | 116 | .478 |
| Follow-up without harmonics on difficult paths | 952 | 60 | 56 | 0 | 114 | .454 |

The earlier harmonic branch alone gave 582 correct and 77 outright reversals. The earlier acoustic model alone gave 922 and zero. We then tried dropping the harmonic branch only on difficult paths. It recovered more light examples at the cost of more false light calls. This follow-up was designed after observing the ten rooms. Treat it as exploratory. The primary tester retains the four-expert average. On 110 trials from the 11 unusual size and weight combinations, the refit got 32 right and the new detector only 10. Large and light or small and heavy voices still need special attention.

The [multi-angle, multi-distance microphone dataset](https://zenodo.org/records/4633508) supplied 34 complete microphone and polar pattern combinations. Each reader was assigned two combinations with three angles (0°, 45°, 90°) and three distances (0.5 m, 1.25 m, 5 m). We equalized speech energy for this test. Of 2,340 virtual trials the refit got **1,727** right, the new detector **1,710** and the follow-up **1,716**. All three found 107 of 324 light examples. The release got 705 of 2,340 ranges right in this test. The gain on reverberation did not generalize to isolated microphone coloration. These measurements do not cover phone-specific processing or speaking within centimetres of a microphone. Source credit goes to J. Franco, B. Băcilă, T. Brookes and E. De Sena, [JAES 70, 882–893 (2022)](https://doi.org/10.17743/jaes.2022.0027).

We explored 18 linear corrections fitted on paired channel versions of development speech before running the refit. Correcting only the harmonic inputs toward the unmodified speech features with ridge penalty 0.1 gave 977/1,300 correct and .433 mean absolute error in the ten rooms. It found only 36/180 light readings there. The same correction increased false light calls on the angle test from 41 to 101 and fell to 98/130 on simulated speech. This was explored after inspection of the room and microphone results and needs a fresh test. The four-expert tester stays unchanged.

On selective simulations, close bass boost yielded 99 /130 correct with the refit and 99 with 0.4.6. Added low-frequency bursts gave 99 and 98. Clipping gave 93 with each. A restricted headset path improved from 87 to 94, with light detections up from one to seven and false lights up from zero to five. Real plosives can differ from artificial air bursts. In a separate local check of recorded devices, the four-expert method agreed on 42 of 48 same-attempt microphone pairs versus 41 for the refit. Intended attempts are weak references. Private recordings supplied no training targets.

### Calibration and recording length

Keep the option to skip calibration. On a separate four-path simulation, skipping gave 95/130 correct with the refit. A two-second probe with a known speaker response gave 98, but light detections fell from seven to five. An unknown speaker gave 90, an idealized flat source 92 and a short speech prefix 92. The speech prefix came from the evaluated take. Real speaker response, microphone processing and room reflections are entangled. No physical speaker or microphone was used.

Comparing beginning, middle and end of the **same 16 long recordings**, predictions differed on 6 / 6 recordings at two seconds, 3 / 5 at four, 2 / 5 at seven and 1 / 0 at ten. The windows overlap more as they lengthen. The tester withholds direction advice when either take lasts less than ten seconds.

Five sequence models used 100 ms bins starting at the first voiced bin. We crossed eight training and eight testing caps for weight (0.1, 0.3, 0.5, 1, 2, 5, 10 and 30 seconds). For the other targets we used all available training frames and the same eight test caps. Three repeats of five speaker folds gave 180 groups of fits and 480 scored conditions. A cap cannot lengthen a recording. With the full available signal, the CNN, dilated CNN, GRU, attention pool and transformer respectively got 88 / 86, 88 / 86, 88 / 85, 91 / 91 and 88 / 88 ranges right. None displaced the ordinary speech benchmark.

## Changes between attempts

[SDVED-TDA](https://github.com/NYCU-Perceptual-Signal-Processing-Lab/Reference-free_Singing_Voice_Timbre_Attribute_Prediction_via_Perception_Informed_Network) gives within-singer contrasts on different songs. There are 22 singers and six titles. Compare 324 non-tied changes, including 76 at least one rating point apart. We tested the speech-trained acoustic model with added emphasis on paired contrasts. Combine 25% of its score difference with 75% of the assisted 0.4.3 difference.

| Method | Direction right /324 | Large changes wrong /76 | Right against pitch /34 |
|---|---:|---:|---:|
| 0.3.2 | 178 / 160 | 35 / 34 | 8 / 11 |
| 0.4.3 assisted | 202 / 183 | 14 / 16 | 29 / 31 |
| 0.4.6 pair blend | 214 / 198 | 10 / 14 | 31 / 29 |

The gain over 0.4.3 was +3.7 / +4.6 percentage points. Singer bootstrap intervals were +0.9 to +6.7 and +1.2 to +8.2. The intervals for the large changes include zero. These descriptive intervals omit model search uncertainty. Singing can differ from speech. Do not equate direction on a song pair with absolute weight accuracy.

A second control subtracted the two absolute range scores from the four-expert model. When the microphone simulation was applied only to the first song it got 196/324 signs right. When applied only to the second song, it got 150/324. On identical songs the median absolute microphone shift was just .075 points. Small repeatability errors can overwhelm genuine small changes. This control is separate from the assisted pair blend.

On 42 public [Berkeley Versatile Voice Dataset examples](https://berkeley-speech-group.github.io/VersatileVoiceDataset/) from three teachers, 0.3.2 identified 3 / 3 of 12 intended weight increases, 0.4.3 identified 11 / 9 and the new blend 11 / 10. Inverse pitch alone got 10 / 10. The extra agreement checks would narrow advice to 6 / 4 changes, all correct, while also triggering on 4 / 2 of 24 pitch or resonance prompts. The clips are 1.31–2.49 seconds and intended changes can differ from perceived ones. These counts precede the duration guard. See the [VVD paper](https://www.isca-archive.org/interspeech_2024/netzorg24_interspeech.html).

## Confidence

We tested probabilities derived from the two 0.4.6 model outputs. Each calibration model learned from predictions on other speakers who were excluded from the underlying fit. On original speech the mean predicted probability was 66.5% and observed correctness was 74.6%. The Brier score was .199 versus .192 for a constant trained forecast, where lower is better. On the ten reserved responses, the result was .199 versus .201. There is little evidence for reliable individual percentages.

| Forecast group in ten rooms | Readings | Mean forecast | Correct | Observed | Mean absolute error | Error at 90th percentile |
|---|---:|---:|---:|---:|---:|---:|
| Under 50% | 116 | 43.9% | 56 | 48.3% | .481 | 1.103 |
| 50–59% | 146 | 55.5% | 99 | 67.8% | .453 | 1.021 |
| 60–69% | 386 | 66.0% | 300 | 77.7% | .425 | .970 |
| 70–79% | 575 | 74.1% | 427 | 74.3% | .473 | .985 |
| 80–89% | 60 | 84.3% | 47 | 78.3% | .822 | 1.453 |
| 90% or more | 17 | 93.0% | 14 | 82.4% | .788 | .989 |

The middle observation by predicted confidence lies in 70–79%. The highest group contains 17 trials from just five voices. Its two-way bootstrap interval spans 0–100%. On originals the highest group had only five examples, all correct. On the simulated microphone four of five were correct. A correct range can still have a large numerical error. Avoid presenting a forecast such as 93% as a validated personal probability.

**How much can we blame disagreement between listeners?** Removing any one vote left the broad range unchanged for 74 of 130 recordings. On those, 0.3.2 scored 31 / 33 and the new detector scored 55 / 59. Even among 13 stable light examples, it detected only 6 / 6. Nine unusual combinations of resonance and weight had stable votes. The model still only recognized 1 / 1 out of nine. For the five very light examples, it recognized 2 / 2. Label ambiguity cannot account for most of this failure.

For the older benchmark, a separate ranking divided the 130 voices into groups of 26. Correct counts from highest to lowest were 21, 21, 23, 18, 16 on originals and 24, 23, 19, 23, 12 on simulated audio. The order was uneven. Separately, split conformal intervals for the CPU refit targeting 90% point coverage required roughly ±1.03 / ±1.00 points on the seven-step scale. For a 90% range target, only about 30/130 readings could be narrowed to one range, and about 24 of those were correct. A confidence interval for a group rate, a prediction interval for a reading and a score for model agreement answer different questions.

## What was trained

**990 input treatments × 9 methods = 8,910 comparisons.** Each row of the next table also crosses three gain treatments (recorded, RMS, local) with two frame selection rules (all or stable). The pitch options use the original, flattening to the person's median, moving the median to 160 Hz while retaining the contour, or holding 160 Hz. Some operations act on waveforms, others on individual analysis frames or on the way frames are averaged.

| Target | Additional factors | Treatments | Comparisons |
|---|---|---:|---:|
| Weight | 4 pitch × 4 tract corrections × 3 harmonic smoothing widths | 288 | 2,592 |
| Size | 4 pitch × 3 tilt corrections × 3 spectral blur widths | 216 | 1,944 |
| Listener impression | 3 noise subtraction × 3 equalization × 2 previous-frame suppression | 108 | 972 |
| Breathiness | 3 tract corrections × 3 noise subtraction × 3 cycle lengths | 162 | 1,458 |
| Contact | 3 cycle alignments × 4 tract corrections × 3 cycle lengths | 216 | 1,944 |

The nine methods are a scale-adjusted fixed rule, ridge, approximate Gaussian kernel, histogram boosting and five neural models. Neural hidden widths are 32/16, 128/64, 320/128/64, ordinal 96/48 and residual 96/48. Each uses three seeds and 40 steps. The residual model learns a correction to the signal rule. The ordinal model adds ordered thresholds. The unadjusted rule is also recorded.

* The screen used 1,882 recordings from four speech sources, each on two paths. Five outer folds and ten pairs of excluded folds support nested selection. A paired exclusion supplies inner predictions in both directions. Each neural treatment and method thus has 15 × 3 fits. This totals 222,750 small neural fits.
* In each outer fold, 25 distinct treatments per target were selected using the development speakers alone. We retrained residual models with six objectives for all targets and three more for weight. Ten repeated four-way partitions and three seeds give another 495,000 fits. These batched repetitions reuse the same data. Pair loss reached 95 / 96 correct on weight. Simple averaging of 25 candidates gave 91 / 96 and missed all 18 light voices on both paths.
* A separate ridge sweep evaluated **214,164 train/test treatment pairs**, including the matching diagonals. It does not repeat all nine methods. For weight, crossing the treatments gave 93 / 92 versus 91 / 92 with matching treatments. Both missed every light voice. Additional experiments include multi-view attention, different loss functions, auxiliary voice traits, explicit rater distributions and control signals.
* The global leaderboards are exploratory. In 100 shuffled-label controls, selecting on the same held-out results inflated mean balanced accuracy to 36.0% versus 33.2% with nested selection. Compare the nested procedures. Results on small subgroups and repeated comparisons remain uncertain even with speaker holdouts.

### Replaying different processing at test time

The five neural architectures each evaluated every training and test treatment pair within a target. This yielded **1,070,820 comparisons**, of which 4,950 repeat the original neural combinations. Each network uses the same fitted parameters for its different test inputs. Counting a given target, family, training treatment and test treatment only once, the original screen and both extensions cover **1,287,954 distinct combinations**. This count excludes additional objectives and stress tests. Different treatment pairs share fitted weights, so it would be misleading to call these individual training runs.

| Target | Neural comparisons | Same processing, rank correlation | Different processing, rank correlation |
|---|---:|---:|---:|
| [Weight](../obj/weight046/weight-crossnet-screen.csv) | 414,720 | .655 / .638 | .652 / .651 |
| [Size](../obj/weight046/size-crossnet-screen.csv) | 233,280 | .895 / .839 | .891 / .835 |
| [Listener impression](../obj/weight046/impression-crossnet-screen.csv) | 58,320 | .879 / .866 | .879 / .867 |
| [Breathiness](../obj/weight046/breath-crossnet-screen.csv) | 131,220 | .727 / .721 | .730 / .703 |
| [Contact](../obj/weight046/contact-crossnet-screen.csv) | 233,280 | .407 / .362 | .349 / .307 |

These are averages of predictions from 25 models selected in the inner speaker folds. The rank correlations describe ordering and are separate from range accuracy. The diagonal checks reproduced all earlier selected single-network predictions. Switching processing at evaluation gave no consistent gain. Sequence modeling helped contact more, with a transformer reaching .488 / .399 and a CNN .478 / .407.

### Where do the light voices disappear?

Across the 414,720 exploratory weight rows the highest individual correct counts were 99 on original and 100 on simulated speech. No row matched both 0.4.4 results. The 25 neural candidates selected on separate speakers gave 90 / 93 with matching treatments and 92 / 91 with different ones.

Both averages missed every light voice. Even before averaging, only 4 / 6 of the 18 light voices had at least one correct vote from the 25 selected networks with different treatments. Accepting just one light vote also gave 8 / 4 false light calls. Most misses begin before the averaging step.

We tested 48 light-versus-rest models using six sets of features and ridge, support vector or logistic classification. We let the extra detector change only a middle result to light. Inner speaker folds selected models and thresholds. Giving missed light readings twice the cost of a false alarm raised light detections from 7 / 7 to 9 / 8 but raised false alarms from 3 / 2 to 7 / 6. Overall accuracy fell from 98 / 101 to 96 / 98. A higher miss cost did not resolve this tradeoff. Keep these detectors out of the tester.

### What changes the signal?

The first screen appeared to favor flattening pitch. A control that ran the same WORLD analysis and synthesis while retaining pitch gave lower absolute error than flattening in 553 of 648 matched original-path comparisons. Mean errors across treatments were .557 before processing, .518 with pitch preserved through synthesis, .535 after flattening and .566 with fixed 160 Hz. Part of the apparent gain came from resynthesis itself. Strong smoothing can erase useful harmonic cues.

When both pitch and resonance pointed against thickness, the earlier blend got only 19 / 31 of 78 comparisons right. Extra emphasis on those conflicts in training raised this to 49 / 48, but ordinary speech fell to 91 / 95 of 130. Each comparison uses two speakers held out together. These pairs reuse people and differ from a change by one person.

### Other voice parameters

* **Size** uses the annotated F2–F4 formants on 516 [VTR sentences](https://www.seas.ucla.edu/spapl/VTRFormants.html). This is an acoustic proxy for resonance. The prior specialist remains competitive. The impression target uses separate listener ratings on the 130 readings and is kept internal. These tasks do not infer a person's identity.
* **Breathiness** training used 296 [PVQD protocols](https://voicefoundation.org/health-science/videos-education/pvqd/). On 400 separate [VocalSet](https://zenodo.org/records/1203819) examples by 20 singers, a simple regression identified the breathier take 190 / 177 times out of 200 for a matched vowel and exercise. The previous network gave 170 / 143 and the fixed rule gave 190 / 165. When vowels differed, the new result was 694 / 567 out of 800 versus 739 / 531 for the rule. Switching the channel on just the straight take dropped the new method to 246/800. Switching it on just the breathy take gave 796/800. This asymmetry exposes channel bias. A large penalty on channel differences reduced prediction drift from 5.50 to 0.50 points on PVQD but increased original-path absolute error from 9.32 to 14.57.
* **Vocal fold contact** uses synchronized electrical traces from [PTDB-TUG](https://www.spsc.tugraz.at/databases-and-tools/ptdb-tug-pitch-tracking-database-from-graz-university-of-technology.html) and [Aalto AVID](https://zenodo.org/records/10524873). We aligned 795 of 800 long AVID paragraphs from 50 people. We trained eight approaches on three training pools with three seeds. For the combined model the training pool contained 12 PTDB and 30 AVID speakers. The paired model tracked 131 / 124 of 140 large changes in 20 held-out AVID speakers. Yet it tracked only 5 / 6 of 12 weight steps by teachers. Electrical occupancy above a threshold is a proxy for contact. Inferring anatomical open quotient or perceived weight directly from it would overstate what was validated.

## Reproduction on the prepared research PC

From `tools/weight-bench`, use the existing Python environment, the [0.4.5 preparation](../train045/README.md), the archived .NET probes, CAM++, WavLM and earlier out-of-fold predictions. The runner sets the local module paths and disables model downloads. Existing inputs and fitted weights are private to the research PC. The code alone is insufficient on a clean machine.

```powershell
python -B train046/pipeline46.py --status
python -B train046/pipeline46.py --start report
python -B train046/pipeline46.py --start signals --stop report
```

The first command counts cached results. The second regenerates the interactive report and runs the aggregate audit. The third runs the complete bench using available caches. Use the named stages for restarts. Logs are under `obj/weight046/logs`. For changes to inputs, partitions, model code or preprocessing, use a fresh output cache for the affected stages. Cached files are keyed by stage and treatment, without automatic source invalidation.

Public archives, if missing, can be obtained separately. Review the source terms before reuse. These commands require network access and enough disk space for the archives plus derived features.

```powershell
python -B train046/teachers_fetch.py
python -B train046/avid_fetch.py
python -B train046/avid_fetch.py --vocalset
python -B train046/avid_fetch.py --microphones
curl.exe -fsSL https://mcdermottlab.mit.edu/Reverb/IRMAudio/Audio.zip -o obj/weight046/mit-ir.zip
```

Use [CHECK46.cmd](CHECK46.cmd) with one WAV/FLAC or a pair from the same person in order. It reads files locally and prints the refit, routed estimate and any direction checks. The local numerical archive contains normalized training features. Keep it private along with all recordings, scores per person and model checkpoints. Full-data models are for external transfer. Never use the tester to score its own training corpus for evaluation. Private device testing in `devices46.py` is separate from the public pipeline. No phone runtime or distribution package is included.

The [8,910 comparison rows](../obj/weight046/comparisons-8910.csv) and [214,164 train and test combinations](../obj/weight046/preprocessing-214164.csv) use the target plus zero-based configuration number as the lookup key. Blank entries mean a metric or factor does not apply. Columns prefixed with original and simulated separate the two microphone paths. Counts of correct, extreme or long examples refer to weight. See `*-screen.csv`, `*-nested.csv`, `*-objectives.csv`, `temporal.csv`, `branches.csv`, `unseen-rooms.csv`, `angle-rooms.csv`, `certainty-groups.csv`, `relative-intervals.csv` and `vowels.csv` in the local results folder for the aggregate tables.
