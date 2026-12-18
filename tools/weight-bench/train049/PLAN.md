# 0.4.9 offline weight experiments

The primary baseline is the three-way mean of the three nominated 5× procedures. Keep the 0.4.8 speaker splits, exclusions and agreed continuous 3× evaluation cost. No new labels. No changes to the app. Use ten held-out predictions per listener-rated reader and treat the reader as the sampling unit. The 125 speakers have only one rated utterance each. The same listener mean applies to the whole recording under channel changes. Never assign it to individual windows as a training target.

## Window length

Compare full files with evenly spaced windows of 6, 10 and 15 seconds, including nominal half-window strides and a quarter stride at ten seconds. Always include both endpoints and use a whole file when the requested length exceeds it. Study shorter internal windows only as parts of complete recordings. Compare simple means, medians, overlap-corrected means and stable-frame weighting. Primary comparison uses a simple mean with ten seconds and a five-second stride on continuous 30-second speech across four real microphones. Check the different-text EARS controls, 14 rated long files, and same-person attempts. Neither EARS nor personal recordings have independent weight ratings.

## Calibration

Skip leaves all estimates intact. Estimate microphone coloration and reliability from speech using channel copies of training voices only. Test a stored reference without requiring a target pitch, clear glide or known weight. For 37 EARS speakers, use three seconds from another reading on the same simulated channel and deliberately mismatched controls. Check the real microphone recordings with other speech from the same person, preserve differences between attempts and avoid centering any speaker on a preset weight. Check the three teachers for responsiveness. Self-calibration on the rated 125 is an audio-only stress test. It cannot establish the transfer of a personal profile to a new rated attempt.

## Shared errors

Test phase and pulse shape separately from the original magnitude features. Use signal-processing proxies for glottal pulses. No direct physical measurement of open quotient is implied. Compare fold-local residual prediction against the frozen three-way mean, measuring new large errors and movement across nuisance edits as well as the original seven cases. These cases were identified in previous results and must not determine training examples, coefficients, or a claim of independent validation.

Report paired uncertainty, adverse changes and checks on response to intended changes. These are exploratory experiments on a small, repeatedly studied corpus. No gain in microphone stability can substitute for listener agreement.
