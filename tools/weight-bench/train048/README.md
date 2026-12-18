# Can TimbraTune choose the best weight model for one person?

[Open the local 0.4.8 report](../obj/weight048/index.html) · [Study design](PLAN.md) · [0.4.7 candidates](../train047/RESULTS.md)

Keep the equal average of the three nominated 5× procedures as the working reference. A small neural gate and a linear rule can both learn to vary the proportions. Neither has a convincing advantage over simply averaging. Keep the duration rule for comparison on long recordings. There is little evidence for locking someone to one estimator. The application remains unchanged.

## Comparison

The corpus has 125 eligible speakers, four listener ratings per speaker and one recording per person. The five 0.4.7 exclusions stay excluded. We used the original and a simulated microphone copy. Each has the same listener target. Each speaker receives equal influence in evaluation. Lower is better.

| Estimate | 3× cost | Absolute error | Light | Medium | Heavy | ≥10 s | Over 1 / 250 | Mic gap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.4.6 refit | 0.3425 | 0.4171 | 0.5485 | 0.3199 | 0.5493 | 0.4485 | 14 | 0.1675 |
| Split | 0.2884 | 0.4075 | 0.5246 | 0.3480 | 0.4726 | 0.4587 | 8 | 0.1267 |
| Focused heads | 0.2973 | 0.4038 | 0.4739 | 0.3497 | 0.4787 | 0.4694 | 10 | 0.1560 |
| Even pair | 0.2938 | 0.4100 | 0.5117 | 0.3623 | 0.4587 | 0.3956 | 11 | 0.1468 |
| Three-way mean | 0.2857 | 0.4025 | 0.5007 | 0.3489 | 0.4643 | 0.4389 | 7 | 0.1367 |
| Neural blend | 0.2848 | 0.4020 | 0.5085 | 0.3470 | 0.4629 | 0.4347 | 7 | 0.1438 |
| Linear blend | 0.2826 | 0.4011 | 0.5055 | 0.3491 | 0.4572 | 0.4292 | 7 | 0.1443 |
| Duration rule | 0.2827 | 0.3981 | 0.5026 | 0.3493 | 0.4478 | 0.4008 | 7 | 0.1396 |
| Duration + linear | 0.2823 | 0.3994 | 0.5033 | 0.3490 | 0.4525 | 0.4141 | 7 | 0.1417 |

Split gives more influence to a neural regressor for light estimates and an acoustic kernel for heavy ones. Focused heads emphasize examples from their own side in training. Even pair averages a kernel and a network. The three-way mean averages the finished outputs of all three procedures. The duration rule smoothly moves from this mean toward Even pair. The midpoint is 10 seconds. There are only 14 long recordings, two light. Giving extra emphasis to Even pair on those recordings was motivated by the previous results on the same speakers.

Compared with the matched 0.4.6 refit, the three-way mean reduced preference cost by 16.6% and average absolute error by 3.5%. The paired 95% interval for the cost change was −0.1031 to −0.0165. For the absolute error change it was −0.0421 to +0.0114. Light and heavy error fell 8.7% and 15.5%. Medium error rose 9.1%. The counts describe this development corpus. The 20,000 paired resamples do not include model search or the uncertainty of collecting a new dataset.

## What a selector can learn

- We tested 43 strategies. The main neural gate had 14 inputs, a 12-unit tanh layer and three softmax outputs. Its inputs describe the candidate scores, differences, duration and signal quality. We averaged seven random initializations. The corresponding linear gate used the same inputs. Other controls included ridge regression, 15-neighbor local estimates, hard picks, a single mixture optimized on training speakers, a median and corrections capped at 0.25 points. We also tested a wider view with pitch and source cues.
- The neural cost change against the three-way mean was −0.0009, with a paired interval of −0.0071 to +0.0049. The linear difference was −0.0031 (−0.0096 to +0.0028). Choosing a single winner with the neural gate raised the large-error count to nine. The bounded neural correction using the same inputs had eight.
- The neural favorite changed between microphones on 41.6% of the 1,250 matched speaker and repetition pairs. It moved 23.1% of the available weight on average. Increasing the consistency penalty on the linear gate reduced switches from 32.2% to 6.1%, but its final microphone gap remained above the three-way mean. The stronger consistency penalties and duration hybrids were exploratory follow-ups.
- On 113 speakers with a unique best candidate, Split won 31, Focused heads 42 and Even pair 40. Only 35 had a lead above 0.05 cost units. On these 35 the neural favorite matched the winner 17 times. A hypothetical chooser given the listener answers could achieve 0.2310 by picking one method per speaker. That is a diagnostic bound for selecting among the displayed estimates.
- For 174 of 250 readings all three estimates missed on the same side beyond the ±0.125 tolerance. The seven errors above one point in the mean came from six speakers. Every displayed candidate missed each one by over a point in the same direction. Three of the seven errors occurred with less than 0.1 points between the highest and lowest estimates. Agreement is insufficient for confidence. A gate cannot correct a shared error without additional information.

## Transfer across attempts and channels

Using the selector weights from another teacher phrase or recomputing them on each example gave the same intended direction counts for the neural gate, 10/12 original and 11/12 simulated. On the six same-speaker practice attempts across four devices the neural gate followed 29/32 intended heavier-versus-lighter pairs whether the proportions came from each file or the other five attempts on that device. These comparisons reuse a few performances and have no independent listener ratings.

Across eight simultaneous four-device takes, the three-way mean had an average microphone range of 0.552 points on complete recordings. We aligned the audio using energy changes, then rescored identical samples in two ways. A continuous 30 seconds gave 0.622. Averaging three consecutive ten-second estimates gave 0.415, a reduction of 33% with improvement in six of eight takes. Intended order slipped from 30/32 to 29/32. In a separate control, joining three spaced excerpts gave 0.578 compared with 0.371 for separate estimates. These two controls overlap. Independently, 37 EARS speakers showed a smaller reduction in the simulated microphone gap, 0.116 to 0.108 using first and last ten-second windows. Between-text movement went from 0.162 to 0.165. Windows often overlap for these shorter files.

A useful next test would collect independent weight judgments for multiple 10–30 second attempts by the same speakers, with pitch, resonance and weight deliberately varied in both directions. The current material can check channel sensitivity and intended movement but cannot establish whether a new personal calibration improves perceived-weight accuracy across attempts.

## Run locally

Use tools/weight-bench on the original research PC with the existing offline package caches, 0.4.7 checkpoints and feature archives, EARS controls, .NET probes and source audio. The private checks additionally need the previous private-check archive and original prepared PCM files. All outputs stay under ignored obj/weight048. Keep raw features, training-derived checkpoints and individual results local.

    python -B train048/run48.py --mode train --private
    python -B train048/run48.py --mode gates --private
    python -B train048/run48.py --mode score --private
    python -B train048/run48.py --mode report --private
    python -B train048/run48.py --mode check --private
    python -B train048/run48.py --file example.wav

The modes start at the additional 50-speaker fits, the selector fits, external replay, report generation and verification respectively. Each proceeds through verification. Omit the private flag to skip the personal recordings. The training stages reuse existing per-model and audio caches. Start with a new output directory if changing the training design. Use the CPU device option on machines without CUDA. A WAV gets a full-file result and, for files at least 30 seconds long, the average of three evenly spaced nonoverlapping ten-second excerpts.

The tests recheck 100 innermost partitions, 200 choices of model pairs and all 50 selector holdouts. They reproduce estimates from saved weights on every held-out speaker and 52 audio paths, compare single-file and batch inference, verify exclusions, and check report links and plotted counts. Historical 0.4.7 fits are inputs. Full-data checkpoints are for external examples only.
