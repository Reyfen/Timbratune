# TimbraTune 0.4.7 · Continuous weight training

[Local comparison and recording plots](../obj/weight047/panel/index.html) · [Study design](PANEL.md) · [Previous spectrogram study](study/README.md)

## Decision

Keep the 5× split as a candidate for testing on new speakers. In the wider follow-up its continuous gate gives the neural network more influence when the audio sounds light and the acoustic kernel more influence when it sounds heavy. Keep the 5× even blend for comparison on long recordings. Leave the app unchanged.

An outward preference is useful when avoiding large inward errors matters. It makes some medium voices sound more extreme on the meter. We do not have evidence that a different penalty ratio on each side is necessary. A method that uses different audio evidence on each side looks more promising.

## What was measured

We excluded R019, R024, R041, R047 and R056 from all fits, including normalization and the microphone selector. We kept every vote and saved the five predictions separately. The 125 remaining speakers supply 16 light, 72 medium and 37 heavy listener means for diagnostics. Training uses the continuous four-vote mean for each recording. The primary metric uses the agreed 3× directional cost with a ±0.125 tolerance. Each speaker has equal influence, divided equally between the original and a simulated microphone. Results average ten held-out predictions per speaker before scoring. A lower value is better.

The 0.4.6 reference below was retrained on the same eligible speakers and outer folds. Historical results on all 130 are not interchangeable with these numbers. The experiment does not isolate a causal benefit of removing the five examples.

### All 80 base designs

Each row averages the same 33 kernel and 47 neural configurations. Error columns show mean absolute error in listener points. The last column counts configurations with their lowest cost at that ratio.

| Training penalty | Cost | All | Light | Medium | Heavy | ≥10 s | Cost wins |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1× | 0.3913 | 0.4620 | 0.6134 | 0.3866 | 0.5433 | 0.4747 | 30 |
| 2× | 0.3891 | 0.4669 | 0.5882 | 0.4091 | 0.5269 | 0.4562 | 17 |
| 3× | 0.3902 | 0.4711 | 0.5782 | 0.4204 | 0.5234 | 0.4478 | 7 |
| 5× | 0.3934 | 0.4777 | 0.5697 | 0.4331 | 0.5247 | 0.4415 | 26 |

In 79 of 80 designs 5× reduced light error compared with 1×. It did the same in 65 designs for heavy voices. All 80 gained on the 14 long examples and lost on medium voices. The designs share speakers. These counts describe the behavior of different models on the same data.

The controlled acoustic plus harmonic blend scored 0.3365, 0.3195, 0.3132 and 0.3080 in increasing ratio order. The 5× minus 1× difference was −0.0285 (paired 95% interval −0.0543 to −0.0048). With continuous density weighting the same sequence was 0.3102, 0.3027, 0.3005 and 0.2998. Density already increases the influence of less common listener scores. At 5× the ordinary blend still had worse light error than 0.4.6.

### Different light and heavy methods

The first grid trained 320 matched model and penalty combinations, 96 additional combinations of unequal penalties and 64 side-focused fits. The latter two experiments use eight reference configurations. The other fixed comparisons reuse these components. Choosing among 16 light and heavy ratios in the same model on the ordinary and density blends scored 0.3019, compared with 0.3010 when the two ratios had to match.

Following the initial results we paired all 47 neural designs with all 33 kernels. The 74,448 combinations per fold include the 16 penalty pairs and three ways to blend. We used the inner speakers to pick one pair per strategy and ratio or eight pairs without repeated base designs. The table shows the single-pair selection rules. Each new speaker receives one estimate using an audio-only gate. Each row describes a procedure evaluated across different outer folds. The full-data pair chosen for a WAV can differ from the pairs in those folds.

| Method | Cost | All | Light | Medium | Heavy | ≥10 s | Errors >1 / 250 | Mic gap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.4.6 refit | 0.3425 | 0.4171 | 0.5485 | 0.3199 | 0.5493 | 0.4485 | 14 | 0.1675 |
| Neural light side 1× | 0.2953 | 0.4035 | 0.5695 | 0.3259 | 0.4828 | 0.4664 | 9 | 0.1163 |
| Neural light side 2× | 0.2910 | 0.4041 | 0.5431 | 0.3361 | 0.4766 | 0.4617 | 9 | 0.1224 |
| Neural light side 3× | 0.2901 | 0.4064 | 0.5406 | 0.3420 | 0.4736 | 0.4602 | 9 | 0.1228 |
| Neural light side 5× | 0.2884 | 0.4075 | 0.5246 | 0.3480 | 0.4726 | 0.4587 | 8 | 0.1267 |
| Even blend 5× | 0.2938 | 0.4100 | 0.5117 | 0.3623 | 0.4587 | 0.3956 | 11 | 0.1468 |
| Kernel light side 5× | 0.3091 | 0.4209 | 0.5872 | 0.3580 | 0.4713 | 0.4273 | 15 | 0.1480 |
| Fixed focused heads 5× | 0.2973 | 0.4038 | 0.4739 | 0.3497 | 0.4787 | 0.4694 | 10 | 0.1560 |

The fixed focused heads emphasize light examples when fitting the harmonic network and heavy ones when fitting the broad kernel. This reduced light error by 13.6% relative to 0.4.6. A medium voice crossed either outer boundary in 15 of 72 original recordings and 15 simulated copies, compared with 9 and 9 before. The neural-light 5× selection rule produced 13 and 12 such mistakes. It identified 7 of 16 light recordings on original audio and 8 on the simulated mic, compared with 7 and 7 before. The light issue remains open.

The best individual base row after inspecting the entire grid was the broad acoustic kernel with density weighting, regularization 0.3 and 5× (cost 0.2875). It performed worse on light voices (0.5787) and long recordings (0.5055) than 0.4.6. This is a retrospective minimum. Ranking by the minimum alone would reward those regressions.

### Interpretation

- For the 5× neural-light procedure vs 0.4.6, the mean inward bias on light and heavy readings fell from 0.480 to 0.342 points. Outward misses beyond the tolerance rose from 8 to 20 of 106. Large outward misses beyond 0.5 points rose from 3 to 6. The mean is still pulled inward.
- The preference cost fell 15.8%. Its difference was −0.0541 (95% interval −0.1009 to −0.0134). The absolute error difference was −0.0096 (−0.0391 to +0.0189). Across the 125 speakers 62 improved and 63 got worse by absolute error. Larger improvements on some recordings drove the mean.
- Under the same split procedure the cost difference of 5× vs 1× was −0.0069 (−0.0182 to +0.0042). The comparison of 5× split with 5× even was −0.0054 (−0.0322 to +0.0228). The size of either advantage remains uncertain. The long-data subset includes just two light speakers. The fixed density blend at 5× had a long error of 0.3822 but worsened the original-to-mic gap to 0.2036.
- Across ten simulated rooms using measured responses, cost fell from 0.455 to 0.359. Across 18 measured microphone configurations it fell from 0.355 to 0.298. The mean original-to-simulated gap dropped 24.4%. In synthetic pitch shifts, movement changed little (0.290 to 0.287). Tract edits moved it more (0.136 to 0.169). Resonance confusion is still a risk.
- On 12 intended weight increases from three external teachers, the full-data 5× split followed 10 original and 11 simulated changes, versus 9 and 7 for the previous refit. Short examples with intended changes cannot establish weight accuracy for sustained practice.
- Intervals resample speakers 20,000 times with channels paired. They omit selection across strategies and retraining uncertainty. This development set has been inspected repeatedly. The ratings partly capture resonance. A new listening test on longer, repeated attempts by the same speakers is the most useful independent check.

## Reproduction on the local bench

Run from tools/weight-bench on the machine with the existing feature and audio caches. The runner uses the offline package paths in train046/pipeline46.py. It expects vi.tsv, the earlier 0.4.6 archives and microphone responses, the original 0.4.7 base and source2 caches, and the Python, .NET and audio dependencies used by that bench. Each model checkpoint remains local because it contains corpus-derived features.

    python -B train047/run_panel47.py --mode train
    python -B train047/run_panel47.py --mode evaluate
    python -B train047/run_panel47.py --mode report
    python -B train047/run_panel47.py --mode check

The first command resumes cached model files and runs all later stages. Use a fresh panel output directory for a new training design. The other commands start at scoring, report generation or checks, respectively. Test a complete file with the final weights as follows.

    python -B train047/run_panel47.py --file example.wav --models cross/light-net/5/1 cross/equal/5/1 specialist/n-h-density~k-a-density/5-5

The evaluator writes results.csv and cross.csv with candidate scores, choices.csv and cross-picks.csv with inner selections, sensitivity.csv with alternate grading criteria and paired.csv with uncertainty intervals. The report links to the local copies. The checks verify both loss implementations and their gradients, all fit masks and test partitions, inner predictions, score reproduction, report interactions and full checkpoint replay. Only aggregate findings and code belong in Git.
