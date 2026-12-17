# Weight lab 0.4.4 · signal separation and confidence

Exploratory checkpoint. No change to the live engine or the 0.4.3 two-file tester. All figures below exclude the private recordings. [Earlier benchmark, setup and credits](../train043/README.md).

## What helped

We sampled six periods at a time, kept the first 12 harmonic amplitudes and removed overall level. A regularized order-16 linear predictor on pre-emphasized frames approximates the tract envelope. The filter reduces its contribution before smoothing across harmonics. Median, percentile spread and mean give 36 inputs to a small network with 32 and 16 hidden units, a weight score and three range logits. This is an approximation that can remove source cues too. It does not measure open quotient. See [evaluation of inverse filters](https://pmc.ncbi.nlm.nih.gov/articles/PMC8279087/).

The 130 [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) speech clips each have four human thick–thin ratings. Only 16 last at least ten seconds. These are repeated five-fold comparisons over ten speaker partitions with original / simulated microphone paths kept together. Simulated clips reuse the original ratings. Counts are recordings, not training runs.

| Estimate | Correct range of 130 | Mean error on seven steps | Light found of 18 | False light of 112 |
|---|---:|---:|---:|---:|
| Raw harmonics | 83 / 87 | .593 / .598 | 3 / 6 | 5 / 6 |
| Smoothed | 81 / 84 | .603 / .594 | 3 / 5 | 8 / 11 |
| Reduced formants, then smoothed | 93 / 97 | .463 / .455 | 6 / 7 | 3 / 2 |
| 0.4.3 acoustic | 96 / 99 | .453 / .442 | 7 / 8 | 5 / 5 |
| Equal mean of 0.4.3 and reduced-formant network | 99 / 101 | .429 / .424 | 8 / 7 | 2 / 2 |

The last row gained three and two correct calls. It still found fewer than half the light voices. It tied 0.4.3 on long speech (12 / 13 correct out of 16). On the 37 [EARS](https://github.com/facebookresearch/ears_dataset) control speakers, changes of words flipped 7 versus 3 ranges and an upward pitch shift flipped 14 versus 11. Mic simulation flipped 2 versus 5. Strong intervention penalties improved stability but pushed predictions toward the middle. These small exploratory differences need replication.

A separate test on [SDVED-TDA](https://github.com/NYCU-Perceptual-Signal-Processing-Lab/APSIPA_2026) compared two songs by the same person. Each fit excluded the test singer and both songs. A network trained on pairs using reduced harmonics reversed 38 / 42 of 76 large differences, compared with 14 / 16 for 0.4.3 assisted. Averaging the two gave 20 / 21. Keep the earlier relative estimator.

## Pitch, size and perceived gender

Pitch flattening used WORLD to replace voiced F0 with each clip's median. Median within-clip pitch variation fell from 2.85 to 0.25 semitones. Using only CAM++ vectors, the unchanged-pitch resynthesis got 90 / 90 right, median flattening 98 / 92 and a shared 160 Hz 78 / 82. The target is the original impression. Nobody rated the resynthesized files.

An independent five-fold diagnostic used G as the original listener-rated masculine–feminine impression oriented toward masculine, P as median F0, S as an inverse normalized geometric mean of F2 and F3 and W as the thickness rating. S is a resonance proxy. The [pitch and vocal tract perception study](https://pubmed.ncbi.nlm.nih.gov/16334696/) motivates testing their interaction. We do not infer identity.

With actual listener G supplied, solving a fitted additive formula for W gave 52 / 60 right and the power formula gave 46 / 48, even after clipping to the scale. A direct regression predicting W from G, P and S got 86 / 86. The additive coefficient on W was just .30–.39, amplifying residual errors on inversion. A predicted G was also tried with inner speaker holdouts. It targets the original G even when trained on flattened audio. The comparison against predicted G is exploratory, with no evidence that a gender estimator is needed for product use.

## Confidence

The target event is agreement with the broad range of the mean of four votes. The classifier's raw softmax, temperature scaling on inner folds and a Gaussian model of held-out score errors were checked separately. See [Guo et al.](https://proceedings.mlr.press/v70/guo17a.html). For score-based estimates the percentage belongs to the range selected by fixed cutoffs. The other ranges retain probability too.

For the repeated equal blend the group above 90% averaged about 95% confidence on each path. It contained only nine examples on each path, all predicted heavy. Actual agreement was 9/9 and 7/9. Approximate Wilson intervals are 70–100% and 45–94%. The observed frequency did not increase consistently across confidence groups. Avoid displaying precise percentages as validated user advice.

## Reproduction on the prepared research PC

From tools/weight-bench with the [existing 0.4.3 dependencies](../train043/README.md), use the bench Python with the same PyTorch package directory on its path. Run the scripts in order. All inputs are local. Cached features, scores and weights in obj/weight044 are private. Use a fresh cache when changing inputs or extraction code.

    $env:PYTHONPATH="$pwd/train044;$pwd/obj/kit-build/WeightLab/runtime/packages;$pwd;$pwd/obj/arrow"
    $env:OPENBLAS_NUM_THREADS='1'
    $env:OMP_NUM_THREADS='1'
    foreach ($stage in 'extract','interventions','acoustic_test','formula','networks','probability','paired','retest') {
        python -B -u "train044/$stage.py"
        if ($LASTEXITCODE) { throw "Stage $stage failed" }
    }

Read repeated.csv, repeated-bins.csv, repeated-by-class.csv, repeated-controls.csv, invariance.csv, paired.csv and formula.csv. The single-partition files neural.csv and same-split.csv are separate diagnostics. Multiple model choices were examined on the same benchmark. The repetitions are not independent replications.
