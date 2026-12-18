# Can we choose a weight estimator from the speaker's audio?

Start with the three nominated 5× procedures from the [0.4.7 study](../train047/RESULTS.md). Split gives a neural net more influence for light sounds and a kernel more influence for heavy ones. Focus blends two regressors trained with extra weight on their own side. Even blends a kernel and a neural net equally. Split and Even select their component models separately.

## Before scoring the learned selectors

Keep the same 125 speakers, 5 exclusions, 10 repetitions and 5 folds. Retain the same 3× evaluation cost and original / simulated microphone weighting. Also compare absolute error, inward bias, overshoot, large errors, light and medium errors, recordings of at least ten seconds, channel sensitivity and trajectory on external examples. Do not select or fit using the excluded speakers, extra channel conditions, teacher examples or private captures. No changes to labels or app behavior.

A simple three-way average already makes seven errors larger than a point in the 250 readings. The three estimates share all seven misses. Test a separate bounded correction as a follow-up to this finding.

- Compare fixed pairs, an equal three-way average, the median, one training-only optimized constant mixture and a smooth duration rule.
- Fit selectors using the estimates alone, estimates with source reliability measures, and a wider acoustic view with pitch and harmonic features. Compare ridge estimates of relative loss, local neighbors, a direct linear gate, and a one-hidden-layer neural gate. Inspect both soft weighting and hard choice. Use no demographics, labels, identities, target voice or paired reference audio at prediction time.
- The main selector is a soft neural gate using estimates and source reliability, compared with the equal three-way average. Repeat without consistency training. Test correction beyond the range of the candidates separately. Keep the model settings fixed across folds. Additional variants are exploratory.
- Score the 25 test speakers only after training on the other 100. For the selector training examples, fit all candidate components on 75, excluding both the speaker's fold and the outer test fold. Pick the best component pair on those 75 using new fits on 50, holding out each scoring fold in turn. This also applies to the auxiliary microphone detector. The three levels never let a selector training speaker's score influence its own candidate predictions.
- Average held-out predictions by speaker before primary scoring. Also report the mean across separate repetitions. Compare on matched speakers with paired 95% resampling intervals. These repeated uses of one small development corpus cannot certify a new-speaker gain.
- Distinguish take-specific gating from personalization. There is only one rated recording per speaker. Use the same phrase on different microphones, the same teacher on different phrases and different attempts by the same speaker to check how well an audio-based choice transfers. External attempts only support direction or consistency checks. Never infer a ground truth from a filename.
