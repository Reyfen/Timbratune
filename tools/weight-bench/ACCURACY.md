# How closely does Weight follow listeners?

**Keep this as an experiment.** On full recordings, combining two estimates cut mean absolute error by 5.9% on original audio and 3.9% through a simulated microphone. The clearest benefit was fewer reversals on large differences. The short-attempt checks below give no basis for telling a learner they got heavier or lighter with high confidence. The production engine is unchanged.

![Four distributions of agreement with listener ratings](accuracy-distributions.png)

## What the distributions count

The [SDVED-TDA ratings](https://github.com/NYCU-Perceptual-Signal-Processing-Lab/APSIPA_2026) describe the perceived thickness of complete [CCMusic performances](https://huggingface.co/datasets/ccmusic-database/acapella). Fifteen trained musicians rated 132 samples on a 1–10 scale. The published means describe 22 singers with six songs each. This is a useful proxy for vocal weight. A singer performing different songs is still a different task from a person practicing conversational speech.

For each recording, compare its predicted order against every other song by that singer. Compare the order with the two mean listener ratings. Skip exact rating ties for direction. Each bar counts recordings by the fraction of these decisions that were correct. A 100% file got every comparison right, 40–<60% is close to an even split and 0% got every one wrong. The median is the score of the middle file after sorting, averaging the middle two for 132 files. Each file has at most five opponents, so moving one decision changes a file's score by at least 20 percentage points. These rates summarize past performance. They cannot give a probability of success for a particular new attempt.

The headline percentage counts each pair once. There are 330 within-singer pairs, including six ties. For magnitude we retain all 330. For direction we use 324. The two conditions use the same source performances and the same listener means.

- **Original** is the closest available approximation to ideal capture. It preserves any coloration already in the recording.
- **Simulated mic** uses the [moderate path](confidence_noise.py). Each singer keeps one of four frequency responses and one reflection delay. Distance changes the bass per recording, and colored noise gives a 20 dB signal-to-noise ratio. This tests recovery of the original judgement after a channel change. Listeners did not re-rate these versions.
- **Real microphones** give a separate [repeatability test](CONFIDENCE.md). The 24 files behind the original 480 comparisons have no independent listener ratings. A repeatable wrong answer can score 100% there.

## Direction and size of error

| Measure | 0.3.2 original | Combined original | 0.3.2 simulated | Combined simulated |
|---|---:|---:|---:|---:|
| Right order, 324 pairs | 178 (54.9%) | 201 (62.0%) | 160 (49.4%) | 189 (58.3%) |
| 95% interval by singer | 47.2–62.7% | 55.6–68.6% | 40.3–58.5% | 53.2–63.9% |
| Right order, 76 gaps ≥1 point | 41 (53.9%) | 53 (69.7%) | 42 (55.3%) | 54 (71.1%) |
| Mean absolute error in points | 0.638 | 0.600 | 0.640 | 0.615 |
| Root mean squared error | 0.809 | 0.761 | 0.807 | 0.772 |
| 90th percentile absolute error | 1.289 | 1.233 | 1.267 | 1.229 |
| Mean error beyond 0.5 points | 0.264 | 0.235 | 0.265 | 0.242 |
| Accuracy weighted by listener gap | 54.9% | 66.9% | 52.6% | 63.8% |
| Mean cost of wrong order in points | 0.284 | 0.209 | 0.299 | 0.228 |

**How big was the miss?** If listeners put A 1.0 point above B and the model puts it 0.2 below B, absolute error is 1.2. If the estimate is 0.2 above, the order is right but the error is still 0.8. The 90th percentile gives a practical sense of the spread. About one comparison in ten missed by more. The half-point sensitivity test charges only the excess over 0.5. This is a chosen tolerance because individual votes are unavailable for this set.

**How costly was a reversal?** Charge the absolute listener gap when the order is wrong and zero if right. An exact prediction tie costs half. This gives less influence to near-ties. Mean cost fell by 26.6% and 23.6% respectively. Dividing the total cost by the sum of absolute listener gaps and subtracting from one gives weighted accuracy. Neither statistic measures the size of an underestimate when the order is right.

**How far are we from measuring the amount?** The average absolute listener gap was 0.630 points. A constant prediction of no change gets 0.630 mean absolute error. The combined estimates averaged just 0.116 and 0.113 points in absolute magnitude. Even for gaps of at least one, mean error was 1.271 and 1.278. The method is conservative enough to hide a real overshoot. Low average error by itself is insufficient.

**Uncertainty.** With 10,000 paired resamples of the 22 singers, the gain in ordering was +7.1 percentage points (95% interval −0.9 to +15.2) and +9.0 points (+2.2 to +15.6). The corresponding reductions in absolute error were 0.038 points (0.015 to 0.060) and 0.025 (0.009 to 0.040). These are intervals for averages with the held-out predictions fixed. The same six songs recur. The intervals omit uncertainty from selecting models, refitting, other songs and new raters. There is no validated per-attempt margin of error.

## What changed in the estimator

1. Replay the frozen 0.3.2 saved-card path. Also compute a spectral contrast between matched vowel-like frames. With similar pitch the earlier contrast got 70/110 directions right and 0.3.2 got 48/110. At wider separations it fell to 97/214 versus 130/214. See [the split](accuracy-clean.csv).
2. Select the matched contrast when the measured median pitches differ by at most one semitone. Use the release direction otherwise. The speaker has no note to hit. The switch uses the current signal only. The diagnostic split above uses 0.3.2 pitch, so its counts need not equal the internal switch counts.
3. Learn a second estimate using [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) speech. Remove the linear relation between mean thickness and log pitch on those speakers. Fit a regularized linear model to the residual using 192 features from a frozen [CAM++ model](https://huggingface.co/csukuangfj/speaker-embedding-models/blob/7829dca2f727a909e19d85983779c16db91a8f98/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx). These features can still carry pitch, content, identity and microphone cues. Removing a linear relation does not prove independence.
4. For each test pair, exclude its singer and **both songs** from scale fitting. That leaves 126 pairs from 21 singers and four songs. Combine original and simulated versions of those training pairs. Convert each method to listener points with a single nonnegative multiplier, including the 0.3.2 baseline. Preserve the raw baseline sign for ranking. Average the two converted estimates equally. The scale conversion is offline and separate from user microphone calibration.

I also tried smooth pitch transitions, three other switch distances, harmonic differences, spectral envelope features, several mixtures and a fit trained only on originals. A lower H1−H2 alone got 55.6% and 58.6%, with absolute errors 0.639 and 0.636. A softer combination including H1−H2 did a little better on simulated audio (59.0%) and worse on originals (59.3%). There is no clear universal winner. [Previous contact and open-quotient checks](VOWELS.md) do not justify identifying an open quotient, glottal behavior or a technique error from this measurement.

The 0.4.0 probe in the [earlier comparison](VOWELS.md) got 55.6% on originals. The 0.3.2 and 0.4.0 probes use pinned code, regardless of the development branch. The current comparison focuses on the released 0.3.2 path.

## Tests for misleading shortcuts

- **Song identity.** The order implied by the other 21 singers alone gets 55.9%. Subtract the typical change for that pair of songs from both the labels and the estimates, using the other singers. Across 330 centered pairs the combined model scores 62.1% versus 53.9% originally and 54.5% versus 48.5% under simulation. Among the 143 cases where the listener direction runs opposite the other singers, it gets only 48.3% and 39.2%, versus 43.4% and 35.0%. This is a diagnostic using known labels, never an input to inference.
- **Pitch.** On the same 110 pairs already within a semitone, the combined model gets 66.4% in both conditions. On the other 214 it scores 59.8% versus 60.7% originally and 54.2% versus 52.3% simulated. The biggest clean advantage is local. Large changes remain difficult.
- **Size as confidence.** When the combined estimate is below 0.05 points in absolute value, it is correct on 50.0% of 78 original and 48.5% of 97 simulated pairs. At 0.2 or more it is correct on 72.4% of 58 and 63.2% of 57. Intermediate bands are nonmonotonic. Giving learners a confidence percentage from the gap would overstate what we know. [All controls](song-control.csv).

## Listener disagreement and spoken voice

The [LibriTTS-VI annotation guide](https://github.com/sony/LibriTTS-VI/blob/main/annotation_guidelines_en.md) includes resonance in the definition of thickness. Here each of 130 readers has just one rated clip. I reversed the seven-point scale so higher means thicker. Across four votes per clip, the median range was two points. For 78 of 130 recordings the range was at least two. The mean absolute distance of an individual from the other three averaged together was 0.795 points. This is a different scale and population from the song study.

I excluded both test speakers' folds from fitting, using only original training audio. A **separate model that explicitly uses pitch** plus the speech residual got 80.2% versus 55.9% for 0.3.2 on 7,670 non-tied original pairs. Pitch alone got 76.7%. Mean absolute errors including ties were 0.611 versus 0.956 on originals and 0.595 versus 0.956 under simulation. This is an easier between-person problem that can reward pitch shortcuts.

Restrict the sample to people within one measured semitone and 0.75 points of listener-rated pitch. Direction agreement on 544 non-tied pairs rises from 40.6% to 64.7% originally and 40.3% to 67.8% simulated. Mean absolute error on 622 pairs falls from 0.692 to 0.581 and 0.707 to 0.570. To allow more disagreement on ambiguous clips I also ignored the first standard error of each difference, estimated from the two sets of four votes. Median allowance was 0.559 points across all pairs. Remaining error on the similar-pitch group fell from 0.285 to 0.199 and 0.297 to 0.187. This is a sensitivity analysis under an independence approximation. It does not establish a perceptual threshold. See [all speech results](speech-test.csv) and [attribution and access](PERCEPTION.md).

## What happens in four seconds?

Take eight evenly spaced four-second excerpts per performance. Independently estimate the change for each pair of excerpts at the same relative position. Use two adjacent two-second spectral windows per excerpt. Compare only sections both estimates can measure. In each condition 2,273 of 2,640 section pairs were usable for magnitude. Removing listener ties leaves 2,230 of 2,592 for direction, with five to eight section pairs per song pair. The excerpts do **not** have their own ratings. A correct measurement of one phrase could still disagree with the whole performance.

| Comparison with whole-song ratings | 0.3.2 original | Combined original | 0.3.2 simulated | Combined simulated |
|---|---:|---:|---:|---:|
| Single section, correct direction | 50.3% | 50.7% | 49.9% | 51.9% |
| Single section, mean absolute error | 0.671 | 0.681 | 0.661 | 0.676 |
| Single section, listener gap ≥1 | 48.1% | 52.8% | 50.4% | 55.0% |
| Median over available sections, correct direction | 50.9% | 50.9% | 48.5% | 50.6% |

The paired 95% interval for the single-section advantage runs from −3.5 to +4.2 percentage points on originals and −2.6 to +6.8 on simulated audio. Taking the median did not recover the whole-recording result. [Full section results](short-test.csv).

**Does high repeatability help?** On originals, among section comparisons with at least 80% repeats in the same direction, 0.3.2 agreed with the song label in 198/420 (47.1%) and the combined model in 180/348 (51.7%). Simulated results were 133/332 (40.1%) and 255/417 (61.2%). These are different selections. Restricting to the largest fifth of predicted changes gave the combined method just 52.9% and 52.7%. Even agreement between 0.3.2 and the combined direction yielded 50.7% and 51.3%. These retrospective groups cannot be treated as calibrated confidence. [Every group](short-confidence.csv).

**Same reader, four real microphones.** The combined model repeated its direction 57.3% of the time on the same input and 50.3% across inputs and sections, versus 86.3% and 75.0% for 0.3.2. Even keeping the same section across devices gave 62.5% versus 79.4%. Median repeatability across inputs and sections fell from 90.5% to 47.6%. [Six conditions](hybrid-repeatability.csv). The combined gaps here use listener points and the raw release gaps use dB, so those two drift magnitudes cannot be compared directly.

**Can we keep some of the release stability?** I mixed the converted release score back into the combined score at five intermediate proportions. With half from each, repeatability rose to 73.9% on one mic and 63.8% across mics. Whole-performance agreement was 61.1% and 56.2%. Four-second errors fell slightly below the release (0.662 and 0.656) but direction stayed at 51.2% and 51.6%. With 75% from the release, cross-mic repeatability reached 73.6% at the cost of simulated whole-performance agreement falling to 51.5%. [All seven proportions](blend-test.csv).

## Implications for coaching

The data here support research comparisons, not a live verdict. A low-confidence result cannot diagnose plosives, open quotient or the user's technique. Report a detected capture issue separately, such as clipping, too little voiced sound or a device change. Allow a short retry in ordinary speech. Keep the optional microphone check available by default with a skip route. Keep calibration separate from the learner's target and avoid normalizing to their most frequent attempts.

The missing validation is independent, blinded ratings of the **actual short spoken attempts** from the same person. Include failed attempts, reversals, overshoots, different vowels and cases where pitch, size and weight move against one another. Randomize A/B order and use a repeated hidden pair and a “can't tell” response. Request a direction and strength of difference separately. Use the same clean audio for ratings and its simultaneous mic captures for robustness. Reserve speakers and phrases before choosing thresholds. An analyst can then measure how frequently high-confidence feedback points the wrong way. No amount of virtual microphone processing supplies those votes.

## Reproduction

Use the historical probes, local data and feature caches described in [README](README.md), [PERCEPTION](PERCEPTION.md), [VOWELS](VOWELS.md) and [CONFIDENCE](CONFIDENCE.md). Run from this directory. The speech test requires the manually rated LibriTTS-VI subset and the song test requires the six local Parquet files plus the rating JSON. The new feature extractor requires onnxruntime and requests. It fetches the pinned public model only if absent and checks its SHA-256. Figures require Pillow and Segoe UI. This experiment performs no playback or microphone access.

    $env:OPENBLAS_NUM_THREADS=1
    $env:PYTHONPATH="$pwd/obj/arrow"
    python -B accuracy_audio.py
    python -B timbre_features.py
    python -B accuracy.py
    python -B accuracy_speech.py
    python -B speech_path.py
    python -B speech_test.py
    python -B magnitude.py
    python -B hybrid.py
    python -B hybrid_control.py
    python -B short_audio.py
    python -B short_test.py
    python -B short_confidence.py
    python -B hybrid_eval.py
    python -B blend_test.py
    python -B confidence_figure.py
    python -B check_accuracy.py

Regenerate affected caches under obj/ if feature extraction or audio changes. All trained coefficients, individual scores, embeddings and source recordings stay local. The aggregate text logs capture the corresponding script output. [Original results](hybrid-clean.csv) · [Simulated results](hybrid-medium.csv) · [Original counts](hybrid-distribution-clean.csv) · [Simulated counts](hybrid-distribution-medium.csv).
