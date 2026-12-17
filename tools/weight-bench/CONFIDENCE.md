# How much should we trust a direction?

Use [listener accuracy and error](ACCURACY.md) to judge whether a direction helps. Use this test to see how easily a direction changes with the words or the microphone. A score of 100% in this test means the same answer every time. A biased device can do that too.

![Distribution of repeatability for 0.3.2 and the matched spectral prototype](confidence-distributions.png)

## Two quantities going in different directions

- **Repeatability goes up when the order holds.** Compare A with B, then count how many repeats gave the same ordering. In the 80–100% group at least four in five agreed. In the middle group, 40–<60%, the repeats were nearly split. In the 0–<20% group more than four in five pointed the other way. The minimum, 0%, means every repeat disagreed. Near-zero differences can reverse easily.
- **Gap drift goes down when the measurement is steadier.** Suppose A minus B was +4 dB and then +3 dB. The direction held and drift was 1 dB. Going from +4 to −3 would reverse direction and give 7 dB of drift. The goal is low unintended drift, while still responding to actual differences. The original size of the gap is not a quality score.

Same test set as the earlier 61 alerts. Six performances by one reader give 15 pairs. Four simultaneous recordings of each performance give 24 audio files. Eight nonoverlapping four-second sections starting near the first speech in each file give 192 clips. Comparing two attempts on the same mic at the same section index gives 480 comparisons. The reading speeds differ. Matching by section index only approximates matching the words.

I applied the same independent repeatability calculation to the unrounded 0.3.2 saved-card score and the raw matched spectral prototype. Neither engine natively outputs this percentage. Every comparison counts, including the prototype's previous 419 abstentions. Positive changes have different acoustic meanings across algorithms. Reversing the overall sign would leave this repeatability test unchanged.

- The idealized **fixed** condition removes device switching. Each direction is checked against the seven other sections on that device. The device itself can still have coloration. Selecting just the USB reference gives mean repeatability of 84.5% for 0.3.2 and 68.6% for the prototype.
- The **other real mics** condition compares with the seven other sections on each of three other inputs, 21 repeats. Each repeat compares both voices on one device. The separate mic-only condition keeps the original section and uses three alternate devices. Inputs were USB, relay, headset and camera.
- The **simulated** conditions keep the original as the starting measurement and add a changed path to the seven other sections. The paths add one of four frequency responses, variable bass boost or cut per take, a delayed reflection and colored noise. Mild, moderate and strong scale coloration and reflections by 0.33, 0.67 and 1 and use 32, 20 and 10 dB signal-to-noise ratios. These are illustrative stress tests.

## Numbers

| Method and condition | Mean | Median | 0% | 100% | Typical drift | 95th percentile drift |
|---|---:|---:|---:|---:|---:|---:|
| 0.3.2 fixed | 86.3% | 100% | 8 | 320 | 2.97 dB | 9.26 dB |
| Prototype fixed | 65.1% | 71.4% | 17 | 72 | 3.36 | 11.75 |
| 0.3.2 other mics | 75.0% | 90.5% | 10 | 181 | 4.42 | 22.05 |
| Prototype other mics | 62.2% | 66.7% | 4 | 7 | 3.70 | 12.46 |

The median is the middle comparison sorted by repeatability. With other mics this was 19/21 for 0.3.2 and 14/21 for the prototype. One repeat moves the score by 4.76 percentage points here or 14.29 points on a fixed mic. A score of 100% is easier to obtain with seven checks than with 21. Mean agreement compares the conditions more directly.

The last column describes the observed absolute change in the score gap across repeats. About one in twenty repeats moved by more. The two dB measures have different sensitivities. The figures include real variation within the performance. This is a practical spread, not a 95% confidence interval for the true weight. The 480 comparisons reuse one reader, six takes, four inputs and eight sections. They cannot establish a population margin of error.

One revealing case was the extra-high small light take minus low small heavy. All eight headset sections of 0.3.2 ranked the first higher, with a median gap of +10.34 dB. The other three mics ranked it lower in all 24 sections. USB had a median gap of −14.50 dB. The headset therefore scored 100% within the device and 0% across devices for the same pair. Intent labels cannot settle which answer was right.

The prototype's 61 previously accepted comparisons averaged 75.0% agreement on other inputs, versus 60.3% for its 419 withheld comparisons. On the very same 61, 0.3.2 achieved 70.4%. This subset was chosen by the prototype. For a fair overall assessment use all 480.

| Group of comparisons | 0.3.2 fixed | Prototype fixed | 0.3.2 other | Prototype other |
|---|---:|---:|---:|---:|
| 0–<20% | 14 | 51 | 50 | 37 |
| 20–<40% | 18 | 27 | 20 | 69 |
| 40–<60% | 54 | 109 | 60 | 109 |
| 60–<80% | 18 | 102 | 79 | 95 |
| 80–100% | 376 | 191 | 271 | 170 |

Assigning each of the 24 recordings the average of its 40 comparisons gives counts in the same five bins of 0/0/0/5/19 for 0.3.2 fixed, 0/0/5/17/2 for prototype fixed, 0/1/3/11/9 for 0.3.2 other and 0/0/11/13/0 for prototype other. A file's average depends on which other attempts it was paired with.

## Accuracy checks

On the separate [human-rated singing data](https://github.com/NYCU-Perceptual-Signal-Processing-Lab/APSIPA_2026), I split each performance into eight evenly spaced four-second excerpts. I used the same measurable portions for both algorithms. Of 2,592 section pairs, 0.3.2 missed 199, the prototype 362. The 2,230 shared results covered all 324 non-tied song pairs with five to eight matching sections per pair. In the 80–100% repeatability bin the section direction agreed with the **whole song** label in 198/420 (47.1%) for 0.3.2 and 316/637 (49.6%) for the prototype. Their corresponding singer-bootstrap intervals were 27.6–67.9% and 36.4–63.6%. These labels cannot tell us how a particular four seconds sounded. [Complete eight-section cases](confidence-listeners.csv) cover 128 pairs. [Sensitivity analysis](confidence-sensitivity.csv) includes all 324.

A separate [known-change control](confidence-controls.csv) used 37 EARS speakers and a digital ±8 dB upper shelf. Across different words, on the unmodified recording path, 0.3.2 detected the shelf direction on 53/74, the prototype on 74/74. On the moderate path it was 44/74 and 70/74. The control orients decreasing H1−A3 toward added treble. It tests a known spectral change, not the listener's definition of heaviness. Perfect results on a finite sample cannot establish perfect accuracy.

## Reproduce

Run the prerequisites in [VOWELS.md](VOWELS.md). Then in this directory run the following. The figure uses Pillow and the Windows Segoe UI fonts. All audio stays local. Recompute the named caches in obj/ if changing stimulus generation.

    $env:OPENBLAS_NUM_THREADS=1
    $env:PYTHONPATH="$pwd/obj/arrow"
    python -B confidence_data.py
    python -B confidence_noise.py
    python -B confidence.py
    python -B confidence_listeners.py
    python -B confidence_figure.py
    python -B confidence_display.py

[Summary](confidence-summary.csv) · [Groups and drift](confidence-groups.csv) · [Time course](confidence-time.csv) · [Pitch breakdown](confidence-pitch.csv) · [Degradation results](confidence.txt). The per-file and per-comparison tables are generated locally as confidence-files.csv and confidence-pairs.csv. Both are ignored by Git.
