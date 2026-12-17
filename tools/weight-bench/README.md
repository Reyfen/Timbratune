# What makes Weight read low?

[0.4.2 offline neural training kit and verification](WEIGHTLAB.md)

[Listener accuracy and size of errors](ACCURACY.md) · [Confidence, microphones and the 61 alerts](CONFIDENCE.md)

[Same-person tests of vowels, words, listener ratings and open quotient](VOWELS.md) · [Offline comparison](compare_attempts.py)

[Virtual calibration and large voice changes](VIRTUAL.md) · [Open the silent virtual lab](virtual.html)

[Follow-up experiments on perception, pitch and microphone calibration](PERCEPTION.md) include external listener ratings and a private listening study.

Timbratune gives live and saved feedback for voice training. A useful weight cue should track a deliberate change within one voice, across vowels and pitch, without rewarding a different microphone or a burst of air. The strongest evidence available here is the same performance recorded simultaneously by four devices. Intent labels are weaker evidence. We have no listener scores for these recordings.

## Reproduction

Run in this directory with .NET 10, Git, Python 3.11, numpy, scipy and soundfile. Requires the two Git objects pinned in run.py and the 32 Rainbow WAV objects already in local Git LFS. No checkout or audio upload. Temporary source, decoded audio and frame tables stay in ignored obj/. The probe uses the Core tests assembly name for internal access.

    python -B run.py
    python -B controls.py
    python -B report.py

The first command builds the historical sources and runs the original recordings. The second runs the paired controls. The third checks data completeness, gain invariance, first-harmonic isolation and sensitivity to a known tilt change. See results.txt for full output. Each row of four microphone values runs USB, relay, headset, camera.

## What changed

The release v0.3.2 (b109597) and dev/v0.4.0 (26913ec) both use H1 minus the peak near the harmonic nearest F3, corrected for three formant resonances. The saved card averages up to 250 voiced frames. The release measures these on a fixed 5500 Hz formant track. The development engine chooses a path through candidate ceilings, changing both the selected harmonic and its correction. The formula itself only changed visibility. The working branch dev/v0.3.3 has no tracked analysis or acoustics differences from the release in this comparison.

The probe uses SavedTrackProvider and WeightModule before display rounding. It measures the saved card, not live smoothing, recording hardware processing or chart clipping. For the low small heavy take, v0.3.2 measured 15.85 dB USB and −8.39 headset. The raw mean H1−A3 fell from 36.85 to 16.00 dB. About 21 of the 24 dB gap was already present before correction. Different frame and harmonic selection also contribute. The app maps below 10 to light and above 12.5 to heavy. A negative result falls outside its nominal 0–20 scale.

## Experiments

The candidate uses the median energy contrast in dB between 500–1500 and 2000–3500 Hz on a fixed 20 ms grid. A periodicity check above 500 Hz and a relative energy gate select frames. This avoids H1, an estimated F3 peak and changes in which 250 frames get sampled. Higher means relatively less high-band energy. Its scale and direction cannot inherit the app zones.

| Test in dB | 0.3.2 | 0.4.0 | Candidate |
|---|---:|---:|---:|
| Median range over four devices | 4.29 | 5.60 | 4.67 |
| Worst range over four devices | 25.33 | 24.26 | 8.57 |
| Gain only | 0 | 0 | 0 |
| Bass boost | 2.00 | 2.20 | 0.24 |
| Bass roll-off | 1.86 | 2.17 | 0.06 |
| Hard clipping | 1.02 | 1.01 | 0.80 |
| Low air puff | 0.71 | 0.92 | 0.45 |
| High burst | 0.54 | 0.56 | 0.44 |
| Double H1 alone | 5.70 | 3.81 | <0.01 |
| Change simulated open quotient | 4.03 | 3.81 | 2.24 |
| Deliberate 8 dB upper-band cut | 1.70 | 2.05 | 7.00 |

After the two range rows, entries are median absolute paired changes over eight examples. The last row is a positive control where a response is desirable. The cut closely matches the candidate bands by design. The USB controls use eight seconds per performance, with fixed 50 ms bursts twice per second. Bass boost, clipping and bursts simulate individual effects of close recording. They cannot establish actual distance or reproduce an articulated stop. The synthetic rows use two vowel filters and four pitches, 100–315 Hz. The toy flow pulse varies open fraction from .45 to .70 with a fixed .20 closing fraction. This changes multiple harmonics. Its effect on perceived weight is unknown. See [Kreiman et al.](https://www.seas.ucla.edu/spapl/paper/Kreiman_2012%20JASA_high_speed.pdf) on speaker variation in the relationship between harmonic amplitudes and open quotient.

Prior work in Timbratune-research/RESEARCH-ALGORITHMS.md §4 found that Hawks–Miller bandwidths improve agreement with a reference correction on steady vowels. Here the same substitution alone increased median microphone range to 8.37 and 9.75 dB. Replacing the mean with a median alone also failed to improve typical device agreement.

## Decision and next test

Keep the production score unchanged pending perceptual validation. On the high large pair, the candidate gave the heavy intent 1.30–2.49 dB less contrast on every device. The release reversed its ordering on camera and the development engine reversed on camera and headset. But the low small heavy intent had *more* contrast than high small light on USB. Pitch and vowel dependence remain plausible. A global sign flip or a new cutoff would outrun the evidence.

1. Test within-person changes against a same-device baseline. Compare the same sentence at matched pitch and vocal effort. Keep breathiness and weight as separate listening questions. Randomize playback order and match playback level. Hold out entire speakers and microphones when choosing parameters.
2. Record simultaneous near and far channels at 5, 15 and 30 cm, swapping matched mics between positions. Include sustained vowels, vowel-only transitions, repeated pa/ta/ka and a read passage. Mark releases and inspect the live trace within 100 ms of each. Test clipping separately with fixed gain and automatic gain control disabled.
3. For an open quotient reference, use synchronized independent glottal measurements where available. Keep H1 changes as a diagnostic. Report the fraction of time the estimator abstains as well as error, especially during low pitch and breathy voice.
4. Before release, require better typical and worst device agreement, preserved listener-ranked changes on unseen voices, and equivalent live and saved behavior. Until then, flag unreliable comparisons across microphones and avoid scoring clipped segments with confidence.
