# TimbraTune 0.4.9 · Harmonic timing, duration and microphone calibration

[Open the local study](../obj/weight049/index.html) · [Initial plan](PLAN.md) · [0.4.8 comparison](../train048/README.md)

Keep the full-file three-way mean as a reference. Carry two duration blends into a fresh listening test. The pitch-adjusted blend best matches the preference for avoiding inward mistakes on light and heavy speech. The plain phase blend has the lowest overall error of the duration blends compared here. Keep skip available. These are offline experiments and the app remains unchanged.

## Listener agreement

Every entry is in points on the continuous scale from 1 light to 7 heavy except the agreed 3× cost and the counts. Lower is better. The microphone gap measures stability between the original and a simulated copy. Each has the same listener target. Each person has equal influence.

| Estimate | Mean error | 3× cost | Light | Medium | Heavy | ≥10 s | Errors over 1 / 250 | Mic gap |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.4.8 three-way mean | 0.4025 | 0.2857 | 0.5007 | 0.3489 | 0.4643 | 0.4389 | 7 | 0.1367 |
| Duration alone | 0.3981 | 0.2827 | 0.5026 | 0.3493 | 0.4478 | 0.4008 | 7 | 0.1396 |
| Duration + phase | 0.3840 | 0.2705 | 0.4717 | 0.3358 | 0.4399 | 0.3958 | 7 | 0.1421 |
| Duration + pitch-adjusted phase | 0.3896 | 0.2671 | 0.4398 | 0.3552 | 0.4348 | 0.3951 | 6 | 0.1427 |

- 125 LibriTTS-VI readers, one utterance each and four listener judgments. R019, R024, R041, R047 and R056 remain excluded. No labels changed. The 16 light, 72 medium and 37 heavy readers are summaries only.
- On light voices, pitch adjustment improved 11 readers and worsened five. Compared with the three-way mean, errors over 0.125 toward the center fell from 25 to 20 of 32 readings and outward misses fell from one to zero. Large inward errors over half a point fell from 16 to 14. The inward bias remains substantial.
- All seven original errors above one point were common to all candidates. The adjusted version reduced three below the threshold and added two. R011 still missed despite unanimous listener votes. All of these cases were under six seconds.
- Only 14 files reach ten seconds, including two light ones. Error on those two barely moved from 0.2199 to 0.2196. The long-file average benefited mostly from the previous duration rule. Giving the phase correction full influence at all lengths increased long error to 0.4047 and the long microphone gap from 0.1448 to 0.1615.
- Compared with the mean, the paired 95% speaker bootstrap interval for change in overall error was −0.0358 to −0.0014 for the plain blend and −0.0309 to +0.0051 for the adjusted blend. When also resampling four votes per reader the ranges were −0.0328 to +0.0066 and −0.0316 to +0.0101. Neither accounts for selection on this repeatedly studied panel. There is no independent confirmation yet.

## What the tests measured

The 0.4.8 candidates remain frozen. Each held-out prediction averages ten speaker-disjoint fits. Each fit uses 100 readers. Within that training set, the correction learns differences between listener means and inner held-out scores. The all-reader coefficients are used only for external demonstrations. The original 195,000 scores reproduce within 0.000002 points on this machine.

1. **Signal.** Measure second differences of neighboring harmonic phases before and after tract filtering. Use the real and imaginary mean and concentration for six triplets in each view. Fit a small ridge correction bounded to ±0.30. The adjusted variant subtracts a quadratic trend in log pitch fitted on training readers. Both reported blends use 0.25 regularization and 0.25 consistency strength on paired channel, pitch and envelope edits. The weight of the even pair increases smoothly from 50% at 10 seconds to over 99% at 20 seconds. The two blends were exploratory follow-ups to the initial pulse and phase screen.
2. **Controls.** Pitch alone reached 0.3971. A model using pitch, three formants and duration reached 0.4006. None of 500 pitch-neighborhood training residual shuffles matched the selected plain blend. That check cannot rule out every shortcut. The median shuffled error was 0.3938. Estimated pulse width and normalized amplitude quotient followed 148 and 113 of 180 increases in synthetic opening duration. Vowel, pitch and tract changes still moved both substantially. Do not present these as measured open quotient.
3. **Continuous penalties.** On the pitch-adjusted correction, 1×, 2×, 3× and 5× inward penalties gave common costs of 0.2695, 0.2690, 0.2692 and 0.2695. Increasing asymmetry helped light voices with a score-only adjustment and hurt them with the richer correction. The preferred blend keeps the earlier asymmetric models and uses a regularized squared residual for the final correction.
4. **Transfer.** On 37 EARS speakers the adjusted blend reduced movement under a close-mic simulation from 0.1285 to 0.0895 and under a ±5-semitone edit from 0.4741 to 0.4600. The rated ±8% smooth envelope edit worsened from 0.1625 to 0.1820. Three teachers provided 12 intended weight changes. The adjusted blend kept 10/12 original directions and fell from 11/12 to 8/12 on simulated mics. Clips lasted 1.31–2.49 seconds. The three reversals were each under 0.07 points.
5. **Time.** Compare all three candidates and their mean on the same audio. A ten-second window and nominal five-second stride reduced the real four-device range from 0.622 to 0.466 across eight 30-second takes. Intended ordering went from 30/32 to 29/32. The 14 long rated files gave mean error of 0.439 for whole files and 0.462 for window averages. The WAV path slightly changes the earlier embedding resampling. The maximum difference from the cached whole-file scores was 0.0025.
6. **Optional calibration.** Three seconds from a different reading requires no pitch target, sustained vowel or glide. Feature compensation helped some real microphone comparisons and hurt others. Reliability weighting reduced the mean EARS gap from 0.1050 to 0.1013. A deliberately wrong channel reached 0.1016. The effect specific to the right device is inconclusive. The real six-attempt test excludes the reference from both sides of each contrast. One offset kept 116/128 orderings and failed to reduce spread. The broad feature correction reduced spread from 0.614 to 0.483 and kept 108/128. These are 32 intended comparisons repeated under four possible other references. Neither EARS nor the private attempts have independent weight ratings.

The measurements were informed by [harmonic phase analysis](https://www.dafx.de/paper-archive/2018/papers/DAFx2018_paper_64.pdf), [iterative inverse filtering](https://www.isca-archive.org/interspeech_2017/mokhtari17_interspeech.html), [normalized amplitude quotient](https://www.csc.kth.se/utbildning/kth/kurser/DT2212/Singing%20Alku%20et%20al%20JASA.pdf) and [inverse filtering limitations](https://pmc.ncbi.nlm.nih.gov/articles/PMC7485927/). The implementations and measurements here are specific to this experiment.

## Reproduce locally

From `tools/weight-bench`, use the original offline packages, .NET probes, prepared 0.4.7 and 0.4.8 archives, original audio, virtual channels, EARS and teacher inputs. Private mode also needs the local matched microphone archives. The CLI works from the local checkpoints. It writes no voice profile for the supplied file. No network, playback or microphone access is needed.

```powershell
python train049/run49.py --mode train --private
python train049/run49.py --mode score --private
python train049/run49.py --mode report --private
python train049/run49.py --mode check --private
python train049/run49.py --file example.wav --skip
python train049/run49.py --file example.wav --reference other-reading.wav --windows
```

Train resumes cached extraction and runs all comparisons. Score starts from extracted features. Report and check use existing scores. Omit the private flag to skip the personal comparisons. The middle three seconds of the reference provide the optional profile. The offline tester compares calibration methods separately on the three-way mean. The two phase blends use no calibration. The numeric scale describes perceived weight only.

The next useful confirmation needs long independently rated speech, including multiple attempts by the same person on different days. Freeze these variants before collecting votes. Include both lighter and heavier changes at similar and contrasting pitches, and record simultaneous inputs when possible. Keep each person's calibration speech separate from the compared attempts.
