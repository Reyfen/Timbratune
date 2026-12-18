# The 94 release-only wins

[Open the local report](../obj/validation049/disagreements/index.html) · [Study plan](HYBRID-PLAN.md) · [Original comparison and datasets](README.md) · [0.4.9](../train049/README.md)

Keep 0.4.9 as the working estimate. The release contains information that sometimes survives changes in microphone and text. None of the combinations tested supported switching the app to a hybrid. No votes, eligibility rules, production settings or existing models were changed.

## What survives

The external test reuses VCTK-RVA Thin judgments on different speech by the same speakers. Thin is a proxy for perceived weight. For the 307 pairs we fixed both endpoints and the mic 1 pitch grouping across all interventions. Each of the 79 speakers can occur many times. The 94 were selected on the first input, so performance on them alone cannot measure generalization.

| Mic 1 release-only cases | Pairs | Release still right on mic 2 | Adjusted 0.4.9 right on mic 2 | Release right on both mics for most other texts |
|---|---:|---:|---:|---:|
| Thinner speaker lower by over two semitones | 28 | 10 | 0 | 7 |
| Within two semitones | 54 | 31 | 4 | 25 |
| Thinner speaker higher by over two semitones | 12 | 9 | 3 | 9 |
| Total | 94 | 50 | 7 | 41 |

- 47 remained unique release wins on mic 2. Of the 28 opposed cases, 20 were ordered incorrectly by over half a point on both inputs in 0.4.9. One speaker accounted for nine of the 28 and seven of the 18 release reversals.
- The release kept 10 of 28 on the second microphone. Five of those ten were right on both mics for a strict majority of up to five further common readings. Only two of the five also agreed with the direction of the separate brightness proxy. The listening review interleaves those five with five disjoint opposed controls and hides the published order. No new judgments were recorded.
- Repeating the 94 on sentences 003, 008, 011, 019 and 021 gave 461 usable pair-texts. For the 50 retained, the release got 179/244 right on both mics. For the 44 lost, it got 26/217. These shorter texts are diagnostic. An additional pooled-text check in the CSV requires at least three other common texts and has 304 pairs.

## Two interventions on the same waveforms

**Microphone.** We split the archived H1*−A3* margin into raw H1−A3 and three formant corrections. The 18 lost opposed cases had a mean raw shift of −6.25 dB, offset by +1.57 dB in corrections. Median aggregation still got 27/28 on mic 1. A separate consistency check required over 3 dB and matching signs on both halves. Of 80 disagreements satisfying that rule on mic 1, the release was right on 48. On mic 2 it was right on 17 of 50.

Using other texts, we estimated smoothed mic 2 minus mic 1 log power spectra per person, removed a midband offset, bounded the response to ±12 dB and filtered the original mic 1 signal. Replaying the release reproduced 61/92 actual reversals plus ten new ones. A shared response reproduced 17 and a mismatched response reproduced 28. The matched filter reproduced 13 of the 18 lost opposed cases. The reverse replay reproduced 60/92. This demonstrates sensitivity to frequency coloration, including placement and room effects. It requires a paired channel and is a diagnostic only.

**Pitch.** WORLD analysis and synthesis on 172 long VCTK inputs and 250 development inputs gave three views each. Keep pitch, move the median halfway to 160 Hz in log space, or move it all the way. Preserve within-take pitch changes. On the 28, the mean mic 1 pitch difference fell from 3.13 to 0.09 semitones in absolute value. Every mic 1 and mic 2 margin moved toward the published direction. The mean signed mic 1 margin improved from −0.899 to −0.056 points. Seven crossed zero on both mics. Among all 307 pairs, correct on both went from 118 to 147 and flips rose from 38 to 57. Those comparisons use the reconstructed control. The original yielded 110 and 34.

The mean mic 1 separation dropped from 0.415 to 0.211, so a smaller microphone gap alone would mislead. The full edit reduced direct two-input ordering from 2,896 to 1,766 of 3,122 relative to the reconstruction. All 15 smaller corrections also exceeded 34 flips. The edited signals were evaluated against original judgments as a robustness test. Changing pitch or rebuilding speech can change the perceived voice. These are no substitute for listeners judging the interventions.

## Combining the algorithms

The initial 122 variations cover raw blends, residuals, pitch attenuation and recovery of the original release signal after removing a quadratic pitch trend. A further 135 use continuous listener and release estimates with agreement controls. Another 64 target residual error or cancel predicted microphone movement. The final 48 test contrast restoration and pitch attenuation. These are 369 settings with shared components. No approach improved both mic totals, both-correct and opposed both-correct while keeping flips and average mic movement at or below baseline.

| Method | Mic 1 | Mic 2 | Both | Flips | Opposed both / 102 | Of the original 28 on both |
|---|---:|---:|---:|---:|---:|---:|
| Release 0.3.2 | 172 | 110 | 95 | 92 | 10 | 10 |
| Adjusted 0.4.9 | 135 | 119 | 110 | 34 | 7 | 0 |
| 10% raw blend | 137 | 125 | 117 | 28 | 6 | 0 |
| Two-output hybrid | 135 | 132 | 121 | 25 | 18 | 1 |
| Same model without the release cue | 134 | 128 | 118 | 26 | 20 | 0 |

The illustrative hybrid, `distilled-flat-0.2-1.15`, fits two ridge outputs on the 192-dimensional speaker embedding. The outputs predict listener means and the pitch-residualized release measure. Training penalizes changes on simulated channels and tract edits. The correction takes half of the bounded weight difference and a quarter of the bounded release term. It adds up to 0.20 points of pitch compensation and expands contrast around 4.2 by 15% up to a bounded change. The matched comparison removes the release term. Neither knows the other endpoint or the microphone at prediction time.

The hybrid gained 26 both-correct decisions and lost 15. The paired speaker interval for the net gain of 3.6 percentage points was −5.2 to +12.3. Its mean absolute device gap across 86 long takes fell from 0.1346 to 0.0971 points, a change of −0.0375 (95% interval −0.0544 to −0.0212). A separate channel-only adjustment without 0.3.2 reached 115 both-correct, 31 flips and 0.1165 gap. It missed all 28. On the 740 separate long audiobook readers the hybrid improved opposed brightness ordering from 32.8% to 45.8%. This is a different question from thickness.

## Direct listener evidence

The 125 eligible development readers each have four judgments on the exact original file. We reuse the same target on the simulated copy. Each direct pair differs by at least one full rating point. Average both endpoints over only those rounds where both were held out together by the same fitted model. The release uses raw dB. The ten-round individual errors use all held-out predictions for a reader.

| Method | Both correct / 3,122 | Opposed / 178 | Light opposed / 77 | Mean error | Light error | Over 1 point / 250 |
|---|---:|---:|---:|---:|---:|---:|
| Release | 1,416 | 26 | 4 | — | — | — |
| Adjusted 0.4.9 | 2,891 | 100 | 54 | 0.390 | 0.440 | 6 |
| 10% raw blend | 2,866 | 72 | 33 | 0.394 | 0.534 | 9 |
| Two-output hybrid | 2,797 | 115 | 49 | 0.430 | 0.638 | 12 |
| Without release cue | 2,822 | 115 | 51 | 0.420 | 0.577 | 14 |

Of 3,533 eligible pairs, 411 never shared a test fold. The 178 opposed pairs involve 91 speakers. The change in opposed agreement is +8.4 percentage points (−6.3 to +27.0), while light error increased by 0.198 points (+0.137 to +0.266). There are 16 light voices, 14 files of at least ten seconds, and only three joint long opposed pairs. We resampled speakers 5,000 times and gave each edge the product of its endpoints’ multiplicities. Intervals omit rater and model-selection uncertainty. This panel has been studied repeatedly.

## Same-person progress

The 30-second captures cover eight takes and four devices. Six attempts by one person supply eight intended contrasts across those devices. The hybrid reduced the mean device range from 0.515 to 0.492 but the intended average contrast collapsed from 0.883 to 0.324. Correct orderings fell from 29 to 25 of 32.

We also left absolute scores untouched and added a term to the difference between two attempts recorded through the same microphone. For the exploratory pitch-compensated rule this was `gain × tanh((change_dB + 0.35 × change_semitones) / 4)`. At gain 0.35, correct directions reached 31/32 and the average device range of the change fell from 0.637 to 0.604. At gain 0.20 the corresponding figures were 30/32 and 0.577. At 0.35, three short independent demonstrators lost two correct directions on each path. On 37 EARS speakers the different-text gap worsened from 0.153 to 0.212, while the paired pitch edit improved from 0.460 to 0.429. These intended directions have no independent weight ratings. The comparison remains experimental.

## Reproduction

Run from `tools/weight-bench` after the original [external validation](README.md) and 0.4.9 private runs. The full study requires their local feature archives, private matched captures, original audio, research runtime, .NET probes and Node. All generated files including the interactive review stay under ignored local storage. The listening review uses relative links to the VCTK cache. No playback is triggered.

```powershell
python -B validate049/run_external.py pairs
python -B validate049/run_external.py pairs-check
```

The check command recomputes the summary tables, intervals and report from the saved replays, checks each audio link and runs a headless unit test on the filter logic. The longer command also recreates the replays and reuses cached resynthesis features.
