# Does the score measure the weight people hear?

**Keep the new estimator experimental.** It is a useful diagnostic for spectral balance. It is substantially more stable under several controlled distortions. It also reproduces some expert distinctions in singing. The tests below do not establish that it measures perceived weight in speech.

## Direct speech test

I used only the human-rated part of [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) by Junki Ohmura, Yuki Ito, Emiru Tsunoo, Toshiyuki Sekiya and Toshiyuki Kumakura, Interspeech 2026. The four professional annotators each rated 130 different speakers on a seven-point thick–thin scale. I averaged their votes for each clip. Individual rank agreement with the other three averaged together ranged from 0.41 to 0.70. Each person contributed one utterance, so this evaluates differences **between** people. It cannot say which of two attempts by the same person is heavier.

The [rating instructions](https://github.com/sony/LibriTTS-VI/blob/main/annotation_guidelines_en.md) include richness of resonance in thickness. They associate some metallic sounds with thinness. That distinction matters when comparing these results with expert metal categories in singing. I found no public corpus in this search with repeated attempts by the same speakers rated directly under Timbratune's training definition.

The app builds provided scores for all 130 clips. The first prototype missed one. I used the 129 clips available for every score. Higher human scores mean thinner. Raw numbers below retain their original sign. Measured pitch is the median F0 of the 0.3.2 weight rows. Its Spearman correlation with thinness was 0.675, and the listeners' pitch rating correlated at 0.772. These correlations do not imply that changing pitch alone changes weight.

| Input | Rank correlation with thinness | After accounting for measured pitch, 95% bootstrap interval | Prediction error with pitch, rating points |
|---|---:|---:|---:|
| Pitch alone | 0.675 | — | 0.632 |
| 0.3.2 H1*−A3* | −0.146 | +0.102 [−0.078, +0.282] | 0.634 |
| 0.4.0 H1*−A3* | −0.051 | +0.131 [−0.042, +0.316] | 0.629 |
| First two-band prototype | −0.103 | −0.067 [−0.240, +0.113] | — |
| New multi-band contrast | −0.050 | −0.091 [−0.261, +0.095] | 0.634 |

Each interval spans zero. Adding 0.4.0 improved error by just 0.003 points in one five-fold split. Adding F1–F3, broader spectral features, or summaries of periodicity and variability did not improve error. The pitch baseline is a diagnostic control, not a proposed weight formula. Partial rank correlations use 1,200 speaker bootstrap draws. Prediction error is out-of-fold RMSE of a linear model using log pitch and optional ridge-regularized features standardized in each training fold.

I also matched speakers within one semitone and 0.75 listener pitch points, with at least one point of perceived thickness difference. In 157 overlapping pairs from 100 speakers the **higher** 0.3.2 reading was on the thinner voice 61.8% of the time. This disagrees with the app's lower-is-lighter rule in this subset. The analogous 0.4.0 figure was 65.0%. The pairs reuse people and the adjusted correlations above are uncertain. A global sign change would be premature. [Detailed output](perception.txt).

## Which errors improved?

The new score uses ten energy bands between 400 and 4450 Hz. It takes medians on periodic frames every 20 ms. The coefficients sum to zero, with positive coefficients summing to one. The score is a dB contrast. A common gain shift cancels. No pitch term enters the score directly. Periodic frame selection can still depend on pitch.

I fitted a linear contrast so expert-labelled neutral and full-metal singing differed at the same note, vowel, singer and mic. I penalized variation across simultaneous mics, sung octaves within mode, and WORLD resynthesis at ±5 semitones. All three shifted versions including zero passed through the same analysis and synthesis. Holding the estimated envelope and aperiodicity fixed isolates some pitch effects. It cannot reproduce a person's actual change in vocal technique.

I fitted on singers 1–2 and EARS speakers 1–48, chose among seven fits on singer 3 and EARS 49–70, then evaluated on singer 4 and the last 37 EARS speakers. The selection balanced matched-mode ordering and nuisance changes relative to the mode gap. It was exploratory, without a preregistered objective. See [development trials](trials.txt) and [held-out tests](validation.txt). The full singing subset has 12,243 files at nominal notes ≤500 Hz. Multiple recordings of one performance share a label. Ambiguous expert labels were excluded from mode comparisons.

| Held-out comparison | 0.3.2 | First prototype | New contrast |
|---|---:|---:|---:|
| Median absolute change for ±5 semitones, 74 comparisons | 1.01 dB | 0.88 dB | **0.50 dB** |
| 90th percentile for the same changes | 4.36 dB | 2.53 dB | **1.26 dB** |
| Median simultaneous mic difference, 1,827 pairs | 2.91 dB | 3.02 dB | **1.97 dB** |
| Median absolute change one sung octave apart, 264 pairs | 8.97 dB | 5.80 dB | **4.33 dB** |
| Median neutral minus full-metal difference | 6.49 dB | 1.12 dB | 7.93 dB |

The last row guards against shrinking all changes to zero. The same-note test has 73 vowel/note combinations recorded through three devices. Higher contrast on neutral than on full-metal was observed in 97.3% of comparisons for the new score. This is the direction chosen for the singing experiment. It is the reverse of the 0.3.2 UI mapping. This metric is not a percentage of human weight judgments predicted.

A second [transfer test](transfer.txt) excluded both the tested singer and the tested device from fitting. Equally weighting the 15 singer/device cases gave 86.9% ordering for large mode differences and 68.7% for adjacent tiers. For singer 1 the adjacent-tier result was 48.4% and median octave drift was about 10 dB. Two test cells had only five large contrasts. A simple low/high alpha ratio did better on adjacent tiers but shifted 4.61 dB with simulated bass boost, versus 0.20 dB for the new contrast.

On the original controlled USB samples, median movement from a low puff fell from 0.71 to 0.11 dB and a high burst from 0.54 to 0.10 dB. The worst high burst still moved 2.04 dB. Simulated open fraction changes moved the new score by 1.19 dB versus 4.03 dB for 0.3.2. These are take summaries, not tests of live plosive behavior or true glottal measurements.

## Personal calibration

On all eight Rainbow performances, typical uncalibrated four-device range got **worse**, from 4.29 to 6.81 dB. The worst range fell from 25.33 to 7.92 dB. I then used only the six owner performances. For each device I subtracted the score of a different reference performance, recorded simultaneously on all four devices. All 30 ordered reference/test combinations were included. This estimates a relative change, with no universal zero.

| Reference | Median range across four mics | Worst |
|---|---:|---:|
| None | 6.81 | 7.92 |
| First 4 s of the same reference on every mic | 1.74 | 2.71 |
| First 15 s of the same reference on every mic | **1.55** | **2.38** |
| 15 s from another speaker | 3.15 | 5.10 |
| 15 s of a different owner delivery on each mic | 4.38 | 6.79 |

These are repeated comparisons on one voice. Even 1.55 dB exceeds the 0.27–0.87 dB difference between the two high-large intent labels. A user reading a phrase on different days may not reproduce a simultaneous calibration. A defensible first product experiment would compare against a personal reference on the same input and flag a device change. [Calibration details](calibration.txt).

I also fitted a personal pitch slope using neutral singing on other vowels, keeping the test singer out of the spectral fit. Slopes ranged from −4.32 to +0.60 dB/octave across four singers. Median neutral octave drift fell only from 4.61 to 4.32 dB. When full metal was 6–12 semitones lower, ordering improved from 77.2% to 81.1%. When higher it worsened from 95.5% to 93.7%. A fixed pitch correction risks suppressing real changes. [Pitch trials](personal.txt).

## Independent checks on speech

[TPUVQ v1](https://isd.pu-toyama.ac.jp/~parham/sp_TPUVQ_v1.html) supplied 982 tokens marked as matching the requested modal, tense or breathy quality. The new estimator returned 928 readings, the first prototype 756 and 0.3.2 all 982. Among 220 modal/tense pairs usable by all methods, the new score had higher contrast for modal only 35% of the time. On 94 pairs within one semitone the result was 35.1%. On 210 breathy/modal pairs the new score was higher for breathy 49% of the time, versus 89% for 0.3.2. Tension and breathiness are distinct from perceived weight. On the 296 PVQD protocols the new score had weak rank correlations with clinician-rated breathiness (−0.011) and strain (−0.110). These results argue against labelling the new number as pressure or strain.

## Direct test on one voice

[Open the local study](obj/listen.html). It uses the owner's Rainbow takes only. Six natural comparisons also appear after WORLD resynthesis targeting a 205 Hz median. The measured pitch within those pairs differed by at most 2.4 Hz. There are also three device comparisons, an identical pair and two reversed repeats. Each trial asks about weight and breathiness separately. The study shuffles placement, matches short-time RMS levels and hides model predictions until completion. Clip timing is approximate and resynthesis can color the sound. Scores are computed on the actual audition clips. No result has been assumed for any listener.

The self-contained file contains private audio. It runs locally and exports responses only when requested. An exported answer uses +1 for the first canonical clip and −1 for the second after undoing randomized presentation, with 0 for unclear. Results describe one listener session. Agreement across listeners, consistent reversed repeats, and few differences on microphone swaps would make the comparison more informative.

## Reproduction and data

Run the [original benchmark](README.md) first to provide the two .NET probes and local Rainbow inputs. Python 3.11 needs NumPy, SciPy, pandas, soundfile, pyworld, requests and pyarrow. For this run pyarrow is in obj/arrow. The local Voice-Analyzer-Dataset/data folder is discovered next to Timbratune, or set VOICE_DATA. For the Toyama test place the unmodified TPUVQ_v1.zip in obj/. No contents of that archive should be redistributed.

From tools/weight-bench in PowerShell, with the original benchmark completed, run the following commands.

    python -B acoustic.py
    python -B external.py
    python -B trials.py
    python -B validate.py
    python -B transfer.py
    python -B personal.py
    python -B calibrate.py
    $env:PYTHONPATH="$pwd/obj/arrow"
    python -B libri.py
    python -B perception.py
    python -B listening.py
    node check-listening.cjs

libri.py fetches only missing public items. The other scripts operate locally. Features are cached as named CSVs in ignored obj/. Regenerate affected caches after changing feature extraction. The listening smoke test uses simulated playback. It checks WAV sizes, response direction, playback gating, repeat positions and completion, without opening a browser.

The LibriTTS-VI annotations were averaged and analyzed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [LibriTTS-R audio](https://www.openslr.org/141/) is by Koizumi et al. (2023), accessed via [mythicinfinity](https://huggingface.co/datasets/mythicinfinity/libritts_r) with [file indexes](https://huggingface.co/datasets/ylacombe/libritts_r_tags). Toyama credit goes to Parham Mokhtari & Daisuke Morikawa (2022), “Introducing a Japanese multi-talker database of laryngeal voice qualities,” Proceedings of the Spring Meeting of the Acoustical Society of Japan, Paper 2-3Q-10, pp. 1165–1166. Research use only, no redistribution. Local corpora include the [Vocal Mode Dataset](https://zenodo.org/records/14276415), EARS (Richter et al. 2024) and [PVQD](https://voicefoundation.org/health-science/videos-education/pvqd/). VMD and EARS are for noncommercial research here. No trained estimator, source audio or individual ratings are bundled into the app.
