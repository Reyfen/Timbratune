# Follow-up on the 94 Thin disagreements

The 94 are selected on the first input after seeing the results. They are diagnostic cases, never training targets. Freeze the 307 original edges and the first-input pitch groups on both microphones. Also check the other five texts, while acknowledging the same speakers and judgments recur. Keep the two human questions separate. No vote edits.

Before testing the hybrids, use the following checks.

- Compare the pitch-adjusted 0.4.9 blend with direct mixtures, an explicit pitch control, and a model that predicts the original 0.3.2 signal across virtual channels. Separate the extra information beyond pitch. Test a bounded correction on its own and alongside partial removal of pitch sensitivity. Use no pair identity, speaker identity, group, mic ID, reference take or listener judgment to route a prediction.
- Fit on the 125 earlier readers only. For their own scores use the same ten rounds of five speaker-held-out folds. Reuse earlier full-file results and fit no VCTK or DreamVoiceDB coefficients. Check held-out original and simulated inputs and the 3× continuous cost. Keep the five prior exclusions.
- Look for gains on **both** microphones, more than 110 pairs right on both, more opposed pairs right on both, at most 34 switches and no increase in mean absolute score shift over the 86 common long takes. Check for compressing all scores. Also report wins given back and large errors. Verify on repeated readings, independent EARS controls, 30-second four-device captures and the separate audiobook proxy.
- Treat searches and intervals as exploratory. A proxy improvement that worsens direct listener error, light speech, real device stability or intended direction is insufficient to replace 0.4.9. On speaker comparisons, resample speakers and use the same draw on both ends of all edges.
