# Continuous weight study · 0.4.7

The initial comparison fixes the previous 130 readers and the 0.4.6 groups before training. Each reader has one original take. Both the original and a simulated microphone are primary evaluation paths. We keep the original listener target on channel copies. Ten other measured rooms, gain, pitch and envelope edits, and three external teachers provide separate checks.

## Primary experiment

The reference y is the mean of four reversed 1–7 thickness votes. The working center is 4. We model the drawing with a zero-cost neighborhood of 0.125 points on either side of y, half the smallest observed step of the four-vote mean. These numbers are proposed choices. The training derivative is continuous. Beyond that neighborhood we use a Huber curve with a 0.5-point knee, a small quadratic term for large errors and a direction multiplier of 1 + 0.60 × sign(prediction − y) × tanh((4 − y) / 0.70). This smoothly returns to equal penalties at 4 and mirrors on the heavy side. Large overcorrections always cost more than small ones in the same direction. Training uses no bins for the targets, weighting, stopping or calibration.

Compare matched continuous training with zero asymmetry, the drawn preference, stronger and milder variants, changes to tolerance and tail growth, and a simple widening of the old score. For the main paired comparison retrain both original branches using the same continuous loss and the original four channel experts. Keep a plain equal blend as the designated candidate. Average ten repeated speaker partitions with paired paths held together. Count all 130 once per channel. Separate later exploratory variants. Use repeated fits for stability, never to inflate the sample size.

Evaluate the proposed penalty on fixed listener averages, mean absolute error, inward bias, overshoot, large errors, performance on longer recordings, rank in pitch conflicts and all diagnostic range counts. Check medium voices and reversals explicitly. Uncertainty intervals resample paired readers. The threshold tables have no role in selecting model weights. An apparent win on the new criterion can conflict with absolute accuracy or microphone robustness.

## Spectra and labels

Use the original 0.4.6 decisions to fix five groups. The main nearby-medium comparison uses only correctly medium results to avoid counting the same person twice in a contrast. Also report all nearby medium references. Compare time-resolved source measures, multiple LPC orders, vowel proxies, stability, disagreement and removal of one vote. Flag conflicts for review without changing the original targets. Test high pitch and small resonance proxies separately from source cues. Repeated audio manipulations cannot establish that a listener was wrong. No automatic coaching changes follow from this research.
