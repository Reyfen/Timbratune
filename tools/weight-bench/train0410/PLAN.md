# 0.4.10 bench plan

Two offline questions follow the [0.4.9 disagreements](../validate049/DISAGREEMENTS.md). Keep the pitch-adjusted 0.4.9 estimate as the reference. Keep original labels, five exclusions, 125 speakers, 10 rounds of five speaker-held-out folds, optional skip, and the 3× directional evaluation. All new data stay local.

## Absolute estimate

Train a small correction against unwanted changes between matched signals. Use within-take pitch changes of ±3 semitones, a separately reconstructed control, microphone changes and tract edits. Keep the original estimate as an anchor. Try light-sensitive constraints that use only audio-derived scores during inference. Do not normalize the input voice to one fixed pitch or use the label to choose how much to correct.

Use the 125-reader development set to select, before inspecting any new model results on external data. Require reduced pitch sensitivity, no deterioration in light mean absolute error, mean signed inward bias, overall error, 3× cost or mean mic displacement, and no increase in light readings pushed past 3.4. Track heavier speech, false light readings, score spread, larger errors and the 14 long files separately. Prefer strong pitch suppression with the preceding checks. Report failures or compromises. Test transfer to ±5 semitone EARS controls, 86 long paired VCTK microphones, pitch-opposed pairs, different words, close-mic and plosive simulations. Treat the results as exploratory given repeated panel use.

## Change between two attempts

Test an antisymmetric estimator that learns the direction of a weight change separately from a point estimate. Hold an entire teacher out of each evaluation on the prior three VVD speakers. Fit no change model on private attempts, DSFD examples or independent controls. Compare with simple 0.4.9 subtraction. Include smaller unwanted differences on pitch and resonance steps, original and simulated mics, four-device consistency, and movement on new words. Keep intended directions distinct from listener judgments. Separate any vocal effort, contact, register and singing proxies from intentional weight. Report durations. Prefer long matched speech and do not pool many snippets into a single long recording.
