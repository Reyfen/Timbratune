# Why 0.4.6 misses light voices

[Six original matrices](../obj/weight046/light-study/six-matrices.html) · [Local spectrograms, intervals and experiments](../obj/weight046/light-study/index.html) · [Bench setup](README.md)

**Keep the current ranges provisional.** The most consequential failure occurs when pitch and size conflict with perceived weight. Moving a boundary cannot repair a reversed ordering. No change to the tester, app, calibration or advice is warranted from this sample.

## Frozen comparison

The original audio retains its recording environment. Simulation adds a virtual microphone, proximity filtering, a reflection and noise at 20 dB SNR. The reference stays fixed. All numbers below give original / simulated counts. Each person appears once per channel. Per-row percentages use valid estimates. Invalid readings count as misses in the totals and the CSV also has percentages of each full row.

| Version | Correct in five /130 | Correct in three /130 | Light or lighter found /18 | False light /112 | Heavy ↔ light | Invalid |
|---|---:|---:|---:|---:|---:|---:|
| 0.3.2 release | 35 / 36 | 50 / 50 | 6 / 8 | 28 / 47 | 16 / 16 | 1 / 3 |
| 0.4.4 archived | 85 / 87 | 99 / 101 | 8 / 7 | 2 / 2 | 0 / 0 | 0 / 0 |
| 0.4.6 four experts | 83 / 87 | 97 / 101 | 7 / 7 | 3 / 2 | 0 / 0 | 0 / 0 |

We reversed and averaged four [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) thickness votes for 130 different readers. The [earlier benchmark](../train043/RESULTS.md) placed the four cuts at 30%, 40%, 60% and 70% of the 1–7 span, giving 2.8, 3.4, 4.6 and 5.2. These are working assumptions. The [release scale](../../../src/Reyfen.Timbratune.Core/Domain/Zones.cs) has only three weight ranges separated at 10 and 12.5. We extended the spacing linearly to 8.75 and 13.75 for this diagnostic. The benchmark flags values outside [0,20) as invalid.

The five reference rows run from overly heavy to overly light with 17, 21, 74, 13 and 5 readers. On each channel 0.4.6 found 5 of the 13 light voices and sent 8 to medium. Of the 5 overly light voices, it called 2 light and 3 medium. Neither research version detected the outermost light range. Only two light recordings were at least ten seconds long and the model missed one of them.

## Evidence collected before boundary fitting

- The 18 original light results of 0.4.6 were identical to the 0.4.4 CPU refit. The archived 0.4.4 detected one additional reader just across the cutoff. Eight of the eleven original misses already occurred in both the acoustic and harmonic branches.
- Among 47 readers below neutral, model scores correlated more strongly with pitch and the size proxy than listener averages did. Spearman correlations were −0.70 versus −0.04 for pitch and +0.68 versus +0.14 for size. Restricting the listener range can weaken correlations.
- All 18 light readers paired with 29 near-light medium readers give 522 comparisons. When the lighter voice was more than one semitone lower, the model ranked 64/181 correctly. Corrected H1 − H2 ranked 137/181 and H1 relative to RMS ranked 134/181. When the lower pitch also coincided with a larger estimated size, the figures were 17/118, 84/118 and 83/118. Those 118 comparisons share 14 light and 21 medium speakers. With higher pitch and smaller estimated size the model got 168/181. Associations and subgroups are exploratory.
- In the matched frame study, the median corrected H1 − H2 difference between missed and detected light voices was −2.81 dB across 346 pairs, with ten missed readers represented. Against the nearby medium group it was +0.06 dB across 680 pairs, including all eleven missed readers. We matched stable speech on pitch, three estimated resonances and relative level, then took medians within each missed speaker. Similar frame measurements do not establish equivalence or identical vowels.
- Relative to unchanged WORLD resynthesis, dropping pitch three semitones shifted 121/130 estimates heavier and removed all ten light calls. Raising it shifted 123/130 lighter. A 12 dB gain reduction changed scores by 0.011 points on average in absolute value. These tests measure model sensitivity. The altered recordings have no listener ratings.
- [Sony’s annotation guidelines](https://github.com/sony/LibriTTS-VI/blob/main/annotation_guidelines_en.md) include richness of resonance in thickness. TimbraTune aims to separate these dimensions. On these votes Krippendorff’s interval alpha was 0.413. Seven of the eleven missed voices stayed light after dropping any one vote.
- [Netzorg et al.](https://www.isca-archive.org/interspeech_2025/netzorg25_interspeech.pdf#page=3) measured weight rankings for one trained teacher. Contact measured with electroglottography reached 84.0% on sentences and inverse-filtered audio reached 67.5%. [Kreiman et al.](https://www.phonetics.ucla.edu/voiceproject/Publications/Kreiman%20Shue%20et%20al%202012%20JASA.pdf#page=5) found substantial variation by speaker in how corrected harmonic contrast tracks open quotient. [Chai and Garellek](https://pubmed.ncbi.nlm.nih.gov/36182308/) motivated our related level-normalized H1 test. No direct open quotient measurement exists for these 130 readers.

## Data-derived boundaries and follow-up trials

Each of ten repeated five-fold partitions holds out whole readers and their microphone copies. We fit decisions from internal predictions excluding both the evaluation fold and the training example being scored. We average held-out scores and cut points across repetitions per reader. For the 0.4.4 fitting follow-up we use the CPU refit because the archive lacks matched inner predictions. The six frozen matrices retain the archived version.

1. Using only training votes, a minimum squared error partition into five consecutive groups of at least three readers gave median cuts at 3.375, 3.875, 4.625 and 5.500. Applying the learned cuts to both ratings and scores changed 46/130 reference assignments and expanded the two light groups from 18 to 47 people. Five-way agreement fell to 64 / 73. These clusters describe the distribution of readings and cannot define what counts as overly light for coaching.
2. Keeping listener labels fixed, fitting four prediction boundaries for maximum exact agreement gave 81 / 88 exact with 4 / 5 broad light hits. Equal importance per range found 13 / 14 at the cost of 33 / 30 false alarms. Optimizing only the light threshold and doubling the loss for a miss found 8 / 9 with 8 / 5 false alarms.
3. Among twelve exploratory residual corrections, a local ridge correction using adjusted H1 − H2 got 85 / 89 exact with 7 / 7 light hits and 1 / 0 false alarms. Its average absolute error on light recordings increased slightly. Another logistic detector using both harmonic cues and the score found 9 / 10 light voices with 6 / 4 false alarms at a one-third threshold. No tested change clearly solves the missed-light problem.

The next independent evaluation should prioritize longer same-person attempts that include lower-pitched light, higher-pitched heavy and deliberately mismatched size. Rate weight separately from resonance. Preserve uncertainty when cues conflict. Avoid inferring speaker identity or gender from these categories.

## Reproduce locally

After preparing the [0.4.6 benchmark](README.md), from the weight-bench directory run the following command on Windows with the same environment and cached inputs.

```powershell
python -B train046/pipeline46.py --start light-study --stop light-study
```

The optional stage writes the matrices first, then measures speech, renders plots, tests interventions and finally evaluates new rules. The last step checks the generated documents, numerical claims, fold isolation and the ordered optimizer. Per-reader plots, raw votes, acoustic features, scores and reduced model data stay under the ignored local output tree. No playback or microphone access is required.
