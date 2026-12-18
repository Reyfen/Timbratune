# Active 0.4.7 training comparison

This experiment supersedes the earlier sketch in PROTOCOL.md. It is an offline research bench. The application remains unchanged.

## Before comparing scores

- Exclude R019, R024, R041, R047 and R056 as complete speakers, including all channel copies, corrections, training statistics and channel routing. Never revise their original four votes. Keep their predictions for separate review only. These were deliberately selected during prior analysis, so they cannot serve as a random independent test.
- Use the other 125 speakers in ten label-blind permutations of five equal folds. Score 25 speakers with models trained on the other 100. Within each outer split, compare alternatives using four inner folds of 25, trained on 75. A fit omitting folds A and B can supply inner predictions for B when A is held out, and vice versa. The detector receives its own training-only fold. Never select using test-fold scores, room stress tests, microphone positions, teacher examples or the five exclusions.
- Repeat the archived 0.4.6 channel-aware design and its general 0.4.4-style arm on the new outer splits. These are matched refits, distinct from earlier published results. The fixed release DSP has no comparable continuous rating scale.
- Compare all 80 weight configurations in sweep47.PANEL at 1×, 2×, 3× and 5× on exactly the same splits. The main controlled comparison averages the broad acoustic kernel with the reduced harmonic network. Report ordinary and continuous density weighting separately. Also test duration weighting. Retain all training observations in either side expert, with smooth emphasis on the one side and no hard labels.

## Loss and choices

For listener mean y and prediction p on a 1–7 scale (large means heavy), let d = max(0, |p − y| − 0.125). Base cost is 1.04 d² through d = 0.5 and d − 0.25 + 0.04 d² thereafter. Divide by the base cost at d = 0.875. For maximum ratio r, multiply by

    1 + sign((y − 4)(y − p)) · (r − 1)/(r + 1) · z²(3 − 2z)
    z = min(1, |y − 4|)

The ratio between two opposite errors of the same size is r once the listener mean is at least one point from neutral. It smoothly approaches 1 near 4. Overshooting still costs something. This matches the preview at 3×. Training uses the same curve as evaluation, with the selected training ratio. The curve is continuous at the center, tolerance edges and knee.

**Judge every method with the same 3× cost** from the design discussion. Average the original and the standard simulated mic equally, then average per speaker. Use no five-class thresholds for training or model selection. Show absolute error, inward shift, overshoot, errors exceeding one point, ordering, light and heavy coverage, medium false calls and the 10-second subset alongside this cost. Repeat metrics after averaging outer predictions per speaker. Bootstrap differences by resampling speakers with paired conditions. These development data have been explored extensively and the intervals do not include the uncertainty of collecting a new dataset.

## Distinguishing the two sides

1. Test all 16 combinations of light-side and heavy-side penalties in the same model for eight reference configurations. At inference each produces one continuous estimate from audio alone.
2. Train two full regressors per penalty and reference configuration, one focused on each side. Apply smooth training emphasis from 0.25 to 1.75, normalized within fold. Blend the two predictions continuously with an audio-only gate using a general model estimate and a transition width of 0.35 points. Also compare different acoustic features on the two sides. There is no oracle using listener scores to pick a side.
3. Compare fixed designs and per-fold model selection. Report the nested choices separately from retrospective best rows. Use the same inner criterion for both. External examples check the direction of within-person steps and sensitivity to pitch and resonance. They have intended changes, without independent continuous listener targets.

## Follow-up after the first grid

The harmonic network on the light side and the acoustic kernel on the heavy side looked promising in the eight reference configurations. Check this observation across all 47 neural × 33 kernel configurations with all 16 penalty pairs, including the opposite direction and a 50/50 control. Reuse the fitted regressors. Test each common ratio separately and allow selection across all 16. In each outer fold use the 100 inner speakers to pick one combination or average eight distinct combinations, allowing each base configuration only once in the eight. Use the same gate and grading rule. No optimization on the long subset or external examples. This extension is exploratory because we have already seen the previous results for these speakers.
