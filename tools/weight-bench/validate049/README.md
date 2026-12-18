# External validation of TimbraTune 0.4.9

[94 disagreements](DISAGREEMENTS.md) · [Local report](../obj/validation049/index.html) · [0.3.2 scatterplots](../obj/validation049/legacy032.html) · [Blind study](../obj/validation049/listen.html) · [Plan](PLAN.md) · [Model hashes](frozen.json)

## Decision

Keep the earlier three-way mean as the reference. Both phase candidates remain research variants. We could not verify an independent public set with compatible human weight ratings attached to the exact long clips. We tested two speaker-level judgments separately. No score was calibrated to the new listeners and no rating was changed. The 1–7 error reductions from the [development panel](../train049/README.md) remain unconfirmed.

## Primary test

In the [published vTAD comparisons](https://github.com/VtaD2025-Challenge/vTAD), the right speaker has more of the named attribute. We expected a lower weight score for that speaker on Thin. We removed both orders of one conflicting pair, then excluded pairs touching four pre-existing app fixtures. That retained 506 comparisons from 535 rows. Of those, 307 pairs spanning 79 speakers had eligible VCTK sentence 023 recordings longer than ten seconds. These are reused judgments on different speech. They cannot establish a mean error in weight points.

| Test | Pairs | 0.4.8 mean | Duration | Phase | Adjusted | Pitch only |
|---|---:|---:|---:|---:|---:|---:|
| Thin on long readings | 307 | 45.0% | 42.0% | 44.0% | 44.0% | 38.8% |
| Within two semitones | 164 | 57.9% | 56.1% | 57.3% | 57.3% | 47.6% |
| Thinner speaker lower by over two semitones | 102 | 15.7% | 8.8% | 13.7% | 13.7% | 0% |
| Matched normalized text | 288 | 44.8% | 42.0% | 44.1% | 44.1% | 37.8% |
| Second real microphone | 307 | 39.1% | 38.8% | 38.8% | 38.8% | 38.1% |

Both variants gained seven correct decisions and lost ten against the mean. The difference was −1.0 percentage point with a paired speaker bootstrap interval of −5.5 to +3.4. Removing one speaker at a time kept the direction unchanged. On the 86 long takes with both devices, the mean absolute microphone gap went from 0.123 to 0.134 for phase and 0.135 for adjusted.

The [authors distinguish Thin, Slim, Bright and Rich](https://arxiv.org/html/2505.09661v1). Among shared judgments in this test, Thin and Bright selected opposite speakers in 206/206 pairs. Thin and Slim agreed in 22/42. The adjusted version reached 80.0% on Slim, but pitch alone reached 85.6%. Those attributes cannot be substituted for the primary test after seeing results.

## Secondary test

[DreamVoiceDB](https://dreamvoiceconversion.github.io/dataset.html) uses eight expert responses on a dark/rich to bright/thin question. Its [raw table](https://huggingface.co/datasets/Higobeatz/DreamVoiceDB) contains 110 VCTK IDs and 790 numeric reader IDs, differing from the published summary of 100 and 800. Of 749 numeric IDs remaining after all 130 previous readers were screened out, 740 had an eligible uninterrupted reading. We used the file nearest twelve seconds from eligible utterances per speaker and checked the decoded duration. The VCTK subset overlaps the primary panel. It supplies a second set of judgments on the same speakers.

| Audiobook pairs | Pairs | 0.4.8 mean | Duration | Phase | Adjusted | Pitch only |
|---|---:|---:|---:|---:|---:|---:|
| At least one rating step apart | 136,026 | 86.3% | 86.6% | 86.5% | 86.5% | 84.1% |
| Also within two semitones | 25,124 | 73.5% | 74.4% | 74.4% | 74.4% | 61.6% |
| Also involving a bright speaker | 7,250 | 70.5% | 72.2% | 71.8% | 71.9% | 66.3% |
| Brighter reader lower by over two semitones | 11,991 | 29.4% | 31.9% | 33.4% | 32.8% | 0% |

A hundred of the 740 readers had average brightness at least 4.5 on the 1–6 response scale. They cannot be treated as confirmed light voices. On 7,250 bright pairs at similar pitch, the adjusted blend improved over the mean by 1.49 percentage points (paired speaker interval −0.29 to +3.35) and fell 0.22 points behind duration alone (−0.83 to +0.36). Pairs share speakers. The duration-only rule explains most of the apparent improvement. The adjusted blend moved only 0.021 points on average from duration alone at the selected lengths.

For the sensitivity checks, we resampled readers with replacement 5,000 times and weighted each pair by the product of its endpoint multiplicities. Intervals describe changes across speakers. They exclude judge variability. We also verified results with tighter pitch matching, a disjoint pairing and alternate sentences. These follow-ups, the old-algorithm comparison and label overlap checks are exploratory.

The 40 eligible development readers who also occurred in DreamVoiceDB only enter a separate check of the human scales. Their reverse brightness and listener thickness rank correlation was 0.479, falling to 0.272 after controlling for log pitch and its square. None entered fresh validation. No pretraining exposure claims are made for the upstream embedding.

## Does the release advantage transfer?

On the very same 307 Thin pairs, 0.3.2 got 172 right on the first microphone (56.0%) and 110 on the second (35.8%). Both new blends got 135 and 119 right. Switching inputs flipped 92 release comparisons and 34 for each blend. The new blends correctly ordered 110 pairs on both microphones versus 95 for 0.3.2. They also got 163 wrong on both microphones versus 120 for 0.3.2. The release retained some complementary information, but its apparent superiority on one microphone did not repeat. On the first mic alone, 0.3.2 got 94 decisions right that the adjusted blend missed, while the adjusted blend got 57 decisions right that the release missed.

## Direct study

The local HTML listening test embeds 48 eligible recordings, with four hidden repetitions. Random selection used source and the brightness panel only, with half the clips from the bright end. This enrichment is deliberate. No model predictions or prior votes are shown to listeners. Local exports have anonymous session IDs. Repeated answers are averaged within a session. The importer takes one latest export per person, skips unrated clips and reports results for clips with at least three sessions. An anonymous session ID cannot guarantee distinct people. No listener data has been collected through this test.

## Reproduction

Use the same Windows research environment and caches as 0.4.9, with Node for the in-memory questionnaire test. From `tools/weight-bench` run the commands below. Fetch downloads only public audio and text into ignored local storage. The existing `obj/train.clean.360.parquet` metadata and offline replay dependencies are prerequisites. The score command reuses cached features. Report and check require no network. The code checks the full-data replay hashes and annotation files. No audio, downloaded votes, local reports, weights or individual responses are tracked.

```powershell
python validate049/run_external.py fetch
python validate049/run_external.py score
python validate049/run_external.py report
python validate049/run_external.py check
python validate049/run_external.py legacy
python validate049/run_external.py rate
python validate049/run_external.py rate first.json second.json third.json
```

[Edinburgh VCTK 0.92](https://doi.org/10.7488/ds/2645) by Yamagishi, Veaux and MacDonald provides dual-microphone speech. [LibriTTS-R](https://www.openslr.org/141/) by Koizumi and colleagues provides restored read speech. We used [utterance metadata](https://huggingface.co/datasets/ylacombe/libritts_r_tags) and [the public audio mirror](https://huggingface.co/datasets/mythicinfinity/libritts_r). New readings use no machine-estimated [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) labels.

## Historical scatterplot

The legacy plot uses all 125 original held-out readers on both paths. A piecewise linear axis maps the release endpoints and two thresholds, (0, 10, 12.5, 20), to (1, 3.4, 4.6, 7). The three out-of-range values are ringed at the edges. This plotting choice yields 49 and 60 readings more than a point from listeners. Alternative conversions and raw points are included. The separate external 0.3.2 rank comparison uses raw scores without this mapping.
