# Does the same person sound heavier on the next attempt?

**Decision.** Keep the production weight scale unchanged. Matching similar sounds makes a known spectral change much easier to detect across different words. The strongest direct listener test still gives little evidence of a reliable weight judgement. A learner should be able to change pitch, size and weight in different directions without the app declaring success or diagnosing technique from a spectral change.

The [offline comparison](compare_attempts.py) is a research instrument. It reports pitch movement, a spectral difference, checks for unreliable input and suggestions for another short attempt. It never uses someone's usual voice or most frequent attempt as a goal. A reference is simply another attempt. The [optional mic check](VIRTUAL.md) can still be offered by default and skipped. No playback, recording or sound device was used here.

## What happens when the words change?

I compared different English sentences by the same person. On one side I sometimes increased or decreased upper-frequency energy by 8 dB with a smooth transition chosen between 1.4 and 2.4 kHz. This supplies a known direction. Ordinary unfiltered attempts can naturally differ in voice quality, so their movement is a stability check. Neither condition establishes a listener's judgement.

Four-second excerpts from the 37 evaluation speakers yielded 222 unfiltered and 444 filtered comparisons. Each method used its own 90th percentile of unfiltered differences on the 22 development speakers as an alert threshold. For the two app builds I oriented decreasing H1*−A3* toward increasing treble for this control only. Listener comparisons below use each app's actual heavier direction.

| Method | Median unfiltered movement | Median signed response to 8 dB | Alert without filter | Correct direction with filter | Wrong direction |
|---|---:|---:|---:|---:|---:|
| 0.3.2 saved card | 1.37 dB | 1.79 dB | 11.3% | 27.7% | 3.8% |
| 0.4.0 saved card | 1.63 | 2.76 | 26.6% | 47.5% | 2.0% |
| Earlier research contrast | 4.65 | 7.49 | 14.0% | 36.5% | 0.5% |
| Similar-sound matching | 1.85 | 7.76 | 9.5% | 90.3% | 0% |

These methods have different sensitivities. Dividing ordinary movement by the response gives 0.77, 0.59, 0.62 and 0.24 respectively. The 60% decrease in raw movement compares the two research versions. A small raw change alone can also mean the method responds weakly to everything. See [both historical builds](release-phrases.txt) and [all variants](vowels.txt).

The [frame extractor](voice_frames.py) keeps periodic voiced windows. The [linear fit](vowels.py) minimizes variation within each training speaker across 13 energy bands while canceling gain and preserving a chosen smooth high-frequency response. To find similar sounds it removes overall level and that response from the matching features. Each frame finds its nearest match in the other utterance. Both directions discard the least similar third before taking median differences. This needs no transcript, named vowel, target note or deliberate glide.

A nonlinear alternative learns a correction from spectral shape. On 1,664 usable Hillenbrand vowels from 139 speakers, median within-person standard deviation across vowels was 11.26 dB for the earlier weights on these frames, 7.76 for the new linear method and 6.53 with the nonlinear correction. Even the latter had a 20.77 dB spread between vowel means after centering per speaker. Isolated vowels remain a serious problem.

## The same instruction can produce different results

The [Vocal Mode Dataset](https://zenodo.org/records/14276415) contains multiple attempts and a separate expert classification. I used one microphone and grouped neutral, curbing and full-metal categories into three ordered levels for a stress test. That ordering is an assumption. Singing mode and spoken weight are different judgements.

- In 153 groups the singer, requested mode, note and vowel stayed the same while the coach's category changed. Of 402 contrasting pairs, 399 were measurable. Similar-sound matching agreed with the proxy order in 61.0%, the earlier research contrast in 64.5%. There were only four singers.
- In the [vowel swap test](cross-vowels.txt), each singer and note needed two vowels, both produced in both categories. I averaged repetitions per cell and swapped which vowel went with the higher category. A robust method should get both assignments right. In 407 neighboring-category blocks the earlier contrast changed its answer on 74.2% of swaps. A tree trained on the other three singers, balancing categories within each note and vowel, reduced that to 30.7%. It got both assignments right in 67.1%. On 669 more widely separated blocks the latter rate rose to 92.1%.
- That same tree fell to 57.5% on the repeated-instruction pairs. Training on successful category contrasts can obscure the ambiguous attempts that matter in practice. Blocks reuse recordings. The earlier contrast has seen some VMD singers, while the balanced tree held out the singer.

## Can listeners hear what the algorithms measure?

[SDVED-TDA](https://github.com/NYCU-Perceptual-Signal-Processing-Lab/APSIPA_2026) provides performance-level timbre ratings by 15 trained musicians, linked to the [CCMusic audio](https://huggingface.co/datasets/ccmusic-database/acapella). I used the published ID mapping and the mean “thick” rating. Each of 22 singers performed six songs. This yields 330 within-singer pairs, six tied. Each rating describes the whole sample. These were separate ratings rather than direct A/B votes.

| Predictor | Agreement on 324 non-tied pairs |
|---|---:|
| 0.3.2 | 54.9% |
| 0.4.0 | 55.6% |
| Matched spectral difference | 51.5% |
| Lower H1−H2 | 55.6% |
| Estimated contact | 50.6% |
| Song identities alone, using the other 21 singers | 55.9% |

The app versions reversed 36 orderings. [Song identity alone](song-control.txt) gave roughly the same direction agreement as the audio methods, although its rating error exceeded always predicting zero change. Removing the usual song difference left matched agreement at 54.2%. This is weak evidence for hearing individual changes. The same recordings contribute to many comparisons.

On 110 pairs already within one measured semitone the matched method reached 63.6%, with an exploratory 54.2–73.0% interval resampling singers. This subset does not represent large voice changes. Automatically matching individual frames within a semitone and adding H1−H2 raised a fitted model from 51.9% to 57.1% with the singer excluded. Adding predicted contact yielded 56.2%. Excluding the singer and both songs yielded 54.9% for all cues. Selecting among loud, quiet, low-note, extreme and other summaries inside training folds reached 53.1%, with an absolute rating error of 0.627 versus 0.630 for zero change. Intervals describe fixed predictions and omit model selection uncertainty. See [pairs](same-voice.txt), [pitch matching](within.txt) and [alternative summaries](salience.txt).


## Open quotient and breathiness

I would keep H1−H2 as an auxiliary measurement and leave open quotient off the learner's display. Open quotient concerns the open part of the glottal cycle. A laryngograph measures a signal related to tissue contact. Its threshold crossings can differ from the start and end of airflow. Subtracting a contact proxy from one cannot establish open quotient. See [Herbst and Ternström](https://pubmed.ncbi.nlm.nih.gov/16966155/) and the [high-speed video study by Kreiman and colleagues](https://www.seas.ucla.edu/spapl/paper/Kreiman_2012%20JASA_high_speed.pdf).

- In [a controlled pulse model](contact-limits.txt) I crossed three known open fractions, two closing durations, four vowel filters, six pitches and three microphone curves. Of 432 cases, 430 were usable. Raw H1−H2 ordered all 142 available extreme open-fraction pairs correctly when everything else stayed fixed. Median H1−H2 range from varying open fraction was 8.27 dB. Varying vowel produced 10.90 dB, microphone 5.91 dB and pitch 26.99 dB. Those numbers depend on this synthetic grid.
- In [PTDB-TUG](contact.txt) I paired 940 speech recordings from 20 speakers with synchronized laryngograph signals. I measured the fraction of three pitch-aligned cycles above 35% of their amplitude range, assuming positive polarity tracks contact. I retained 45,507 of 67,354 audio frames after checks for consistent cycles, amplitude and pitch agreement. The sensor and reference pitch were used for labels and quality checks only.
- An audio model trained on 12 people had median within-person rank correlation 0.428 for eight other people and 0.347 after centering within each person's semitone bins. The four higher-median-pitch test speakers ranged from −0.081 to 0.284. Their signals were also weaker, so these results cannot separate pitch and sensor quality. Stricter filtering and a 50% threshold did not resolve this. The predictor ordered only 62% of the controlled extreme pairs correctly.
- I also tried [relative harmonic timing](harmonic-timing.txt). Second differences of harmonic phase remove a common delay and polarity reversal. Timing alone gave median 0.109. Adding it to the spectrum gave 0.385. Neither justified displaying a physiological estimate.

In [verified Japanese recordings](spoken.txt) from TPUVQ, the release score was 8.70 dB higher for breathy than modal production on 215 matched single-vowel pairs. The matched spectral difference was −0.82 dB and its pitch-adjusted companion −0.22 dB. These are medians, with considerable scatter and different scales. An acoustic response to airiness could produce a confusing heaviness reading. These voice quality labels leave actual perceived weight unknown.

## Rapid attempts and large changes

[Reversal simulation](turns.txt) compared the latest two seconds against two previous two-second phrases. The reference and attempt contained different words. In 436 abrupt reversals a four-second trailing score pointed the old way 17.0% of the time. Requiring a strong recent change reduced this to zero observed and got the new direction on 75.2%. When returning to an unfiltered burst, residual alerts fell from 45.6% to 8.7%. These are constructed boundaries, without a live detector of when a person starts a new attempt.

Then I crossed pitch shifts of −16, 0 and +16 semitones, frequency-axis scales of 1/1.18, 1 and 1.18, and independent high-frequency changes of −8, 0 and +8 dB using WORLD. Pitch was limited to 75–460 Hz. Observed median pitch changes ranged from −12.73 to +14.44 semitones. Frequency-axis scaling is only a simulation of changing vocal size.

The [large-shift trial](jump-test.txt) exposed a failure of ordinary phrase thresholds. The unfiltered alert rate rose to 42.0%, or 59.7% when pitch and size scale moved in opposing directions. Simply raising the threshold caught only 12.7% of imposed changes. A [second estimator](guard.py) learns to remove within-person variation in simulated speech using spectral shape, periodicity and measured pitch. It trains on different phrases and smaller pitch shifts. Both estimates have to point the same way and exceed development thresholds. This sacrifices sensitivity.

| Before testing sound overlap | Unfiltered alerts | Right for ±8 dB | Wrong for ±8 dB | No direction for ±8 dB |
|---|---:|---:|---:|---:|
| Ordinary phrases, both estimates | 0.9% | 52.7% | 0% | 47.3% |
| Large shifts, first estimate | 42.0% | 65.4% | 4.5% | 30.1% |
| Large shifts, both estimates | 7.1% | 48.8% | 0% | 51.2% |
| Broken speech, both estimates | 9.5% | 46.6% | 0% | 53.4% |
| Broken speech with hidden mic swap, both estimates | 35.1% | 48.6% | 1.4% | 50.0% |

[Counts and alternatives](gate-test.txt). The large shifts yielded 972 of 999 usable comparisons across 37 evaluation speakers. The broken speech test uses four-second clips with 390 ms bursts, wobble, overshoot, different words and changing pitch and size together. [Other combinations](combine.txt) were sensitive to microphone changes. Perturbations reuse audio and people. Zero observed mistakes gives no guarantee for a new speaker. A change of microphone or position can mimic the exact spectral change we are trying to measure.

The [two-estimate check](guard-transfer.txt) agreed with the coach proxy on 60 of 74 emitted comparisons but skipped 325 more. Applied to entire songs it emitted only two decisions on 324 pairs and got one right. Selective agreement is useless without coverage. In eight local speech clips per condition, the input checks flagged all eight hard-clipped signals even after gain reduction. Simulated bass boost, bass roll-off, low air puffs and high bursts produced no directional alerts. These controls do not model an actual articulated stop, changing mouth distance or every kind of distortion.


## When the two attempts have no comparable sounds

Nearest-neighbor matching always chooses something, even across two unrelated vowels. The final [overlap check](overlap.py) compares how far the two sets of spectral shapes are from one another relative to the variation within each set. It uses middle frequencies with overall level and the assumed high-frequency response projected out. For very steady sounds, even small differences can appear large by this measure. I therefore allow a comparison if the absolute distance between the two median shapes is small.

I set the relative limit at the 95th percentile of unfiltered development comparisons under large shifts. I set the absolute exception at the fifth percentile of different-vowel distances for eight Japanese speakers. The other eight had been seen in earlier exploratory summaries, but their pairs were excluded from choosing that cutoff. [Comparison of four alternatives and the exception](overlap-test.txt).

| Check on the other eight speakers | Pairs | Accepted as comparable | Directional alerts before | Alerts after |
|---|---:|---:|---:|---:|
| Different vowel, same verified quality and requested level | 664 | 5.0% | 307 | 11 |
| Same vowel and level, different verified quality | 323 | 70.9% | 56 | 30 |

The difference is mainly a refusal to compare. Acceptance does not by itself mean either cue moved. A change of category does not guarantee a change in perceived weight. Without the absolute exception the check accepted only 26.3% of the same-vowel pairs. With it, the full rule retained 99.5% of comparisons on ordinary phrases and 97.4% on the large shifts as comparable. In the latter test it issued 22 alerts out of 324 without a filter. It identified the imposed direction on 309 of 648 changes, gave zero opposite directions and withheld the other 339. On the difficult coach pairs only 25 of 399 received a direction and 20 agreed. On the 16 local imposed reversals, six received the new direction, ten received no direction. The unguarded check had caught all 16.

[Six existing attempts from one reader](repeatability.txt) made the tradeoff concrete. I compared eight four-second sections across four simultaneous microphones, always comparing attempts within the same microphone. Reading rates vary, so section numbers are approximate matches. Raw differences changed sign across sections for 51 of 60 attempt-pair and microphone combinations. They changed sign across microphones for 64 of 120 attempt-pair and section combinations. The final checks emitted 61 directions on 480 comparisons. None of the 192 comparisons across sections of the same take triggered. No two emitted directions conflicted across microphones, but only 13 of 120 comparisons had at least two microphones issuing a direction. The intended high, large, heavy versus light contrast produced only one alert out of 32. The reader's intentions cannot tell us which attempts worked.

## What to tell someone practicing

A voice that is common for one person can be exactly the voice they want to change. Keep microphone setup separate from their chosen goal, and keep a previous take available as a reference even after many unsuccessful attempts. Never infer a desired gender or target from pitch. A change can be large and still be intentional. The app should preserve independent pitch and size feedback when weight is unclear.

- If input is distorted, suggest moving back slightly or lowering gain.
- If the sounds differ too much, invite the same few words twice. No pitch matching or sustained notes.
- If a new burst contradicts the preceding one, clear the old direction. Avoid inferring technique or an overshoot when only pitch or resonance changed.
- If spectral change is supported, it can be logged for research. There is still insufficient evidence for a “too heavy” or “too light” verdict.

The missing evidence is blinded spoken comparisons of actual attempts by the same person. An informative design crosses two short phrases with two attempts, including unsuccessful attempts. Listeners compare A1 with B1, A2 with B2, A1 with B2 and A2 with B1. Also compare A1 with A2 and B1 with B2. Balance order and playback level, repeat some pairs reversed and include identical audio and simultaneous microphone swaps. Ask about weight, breathiness, pitch and size separately, with an unclear option. Keep whole speakers, phrases and recording setups out of training. Report disagreement between listeners, wrong directions and coverage separately for large pitch shifts, accidental reversals, overshoots, breathy voices and short bursts. The learner need not rate their own attempt. No listening session was conducted here.

### Private crossover study

[The crossover generator and scorer](crossover.py) prepares 24 randomized trials using existing recordings by one reader. Each of three delivery pairs contributes two corresponding section comparisons, two crossed section comparisons and two within-take comparisons. Three microphone swaps, one identical pair and two randomly selected reversed repeats complete the study. The three delivery contrasts sample intended weight, extra airiness and a large simultaneous shift. The file names never count as listener answers. Three-second excerpts at two offsets approximate corresponding passage sections. Exact phonetic alignment is unverified.

Listeners answer four separate questions about perceived weight, breathiness, pitch and size. The private key stores both historical scores, the raw matched cue and the guarded whole-excerpt decision. The guarded version withheld all 12 between-take judgements in this pilot set. That is a coverage failure worth retaining in the report. The output separates withheld estimates from disagreement and tracks whether a listener gives the same direction across all four assignments. The exported answer file contains no audio or model scores. The study page itself embeds private audio and belongs in ignored obj/ only.

    python -B crossover.py
    node check-listening.cjs --crossover
    python -B crossover.py path/to/crossover-responses.json

The first command builds the page and tests the scorer with simulated answers. The second runs ten randomized sessions against a playback stub. The third is only for a future response file. No real votes are present. This pilot can identify failures on one reader. Generalization still requires independent speakers and ratings.

## Reproduction

Run in tools/weight-bench with Python 3.11, NumPy, pandas, SciPy, scikit-learn, pyworld and soundfile. For the offline comparator only, use the local EARS inventory and WAVs in Voice-Analyzer-Dataset/data next to Timbratune or set VOICE_DATA. The first two commands create ignored local feature caches. The CLI fits research weights from these caches, so it is unsuitable for a real-time loop.

    $env:OPENBLAS_NUM_THREADS=1
    python -B vowel_data.py --train-only
    python -B jumps.py
    python -B compare_attempts.py reference.wav attempt.wav --same-input

Only use --same-input for a known matching microphone and settings. Without it the tool returns a microphone check. Calibration is optional. The comparison uses up to the final four seconds in each file and requires recent speech. Both files need at least one second of audio and enough usable frames. A positive diagnostic shift means more relative upper-frequency energy. The JSON reports the recent pitch difference in semitones, separate from the spectral direction. The code cannot detect every change of route, distance, processing or input quality.

For the other tests, run the earlier [historical builds](README.md), [external corpora](PERCEPTION.md) and [virtual benchmarks](VIRTUAL.md) first. Use the local PTDB-TUG audio, laryngograph and reference pitch tracks, Hillenbrand segments, EARS and VMD. TPUVQ is credited in [PERCEPTION.md](PERCEPTION.md). For the six songs use the unmodified [SDVED-TDA ratings](https://raw.githubusercontent.com/NYCU-Perceptual-Signal-Processing-Lab/APSIPA_2026/main/SDVED_TDA.json) as obj/thick.json and [CCMusic parquet files](https://huggingface.co/datasets/ccmusic-database/acapella/tree/main/default) as obj/song1.parquet through obj/song6.parquet. The original ID order matters. Source audio, labels, data caches and any fitted models stay local for research. No redistribution of the recordings or inclusion of trained weights in an app is intended.

    $env:PYTHONPATH="$pwd/obj/arrow"
    python -B songs.py 032 040
    python -B contact_test.py
    python -B contact_limits.py
    python -B harmonic_timing.py
    python -B vowel_data.py
    python -B vowels.py
    python -B release_phrases.py
    python -B same_voice.py
    python -B song_control.py
    python -B within.py
    python -B salience.py
    python -B cross_vowels.py
    python -B broken.py
    python -B combine.py
    python -B turns.py
    python -B jumps.py
    python -B jump_test.py
    python -B spoken.py
    python -B gate_test.py
    python -B overlap_test.py
    python -B guard_transfer.py
    python -B check_attempts.py
    python -B repeatability.py

The speech split uses EARS people 1–48 for fitting, 49–70 for development and 71–107 for evaluation. The phrase tests use sentences 16–21 and the jump test uses 22–24 for development and evaluation. I reused the evaluation speakers across experiments, so all results remain exploratory. The historical probes read pinned Git objects without switching branches. The fixture checks also require local LFS objects for the Rainbow takes and owner takes 24 and 25. Cached CSV and NPZ features in obj/ are reused by filename. Regenerate affected caches after changing an extractor or source material.
