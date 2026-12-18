# Spectrogram investigation of the five light-side groups

[Open the local study](../../obj/weight047/study/index.html) · [Matched excerpts](../../obj/weight047/study/five.png) · [Identical votes](../../obj/weight047/study/votes.png) · [Whole recordings of missed voices](../../obj/weight047/study/missed.png)

This study inspects archived **0.4.6** predictions. The directory name identifies the research cycle. No predictor, decision boundary, training weight or label was changed. The study is independent of the earlier training proposal in the parent directory.

## Findings for discussion

The four [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) thickness votes include [resonance in their definition](https://github.com/sony/LibriTTS-VI/blob/main/annotation_guidelines_en.md). A voice coach may want to distinguish source weight from size more strictly. An acoustic disagreement does not establish a labeling error. Keep every vote and use the discrepancies for a blind review.

The 130 speakers each have one recording. We reversed the supplied scale to make 1 lightest, 4 neutral and 7 heaviest. The original 0.4.6 groups stay fixed for microphone controls. Each table entry after the count is a median across speakers. The extra 29-speaker check includes all means of 3.50 or 3.75 irrespective of the prediction.

| Listeners → estimate | Speakers | Four-vote mean | 0.4.6 | Hz | Corrected H1−H2 in dB | Stable interior in dB |
|---|---:|---:|---:|---:|---:|---:|
| Light → light | 5 | 3.00 | 3.279 | 219 | 10.67 | 10.15 |
| Light → medium | 8 | 3.25 | 3.871 | 188 | 7.38 | 7.37 |
| Nearby medium → medium | 25 | 3.50 | 3.759 | 196 | 7.06 | 6.93 |
| Medium → light | 3 | 3.75 | 3.368 | 210 | 7.30 | 7.22 |
| Overly light → any | 5 | 2.75 | 3.492 | 195 | 9.37 | 9.27 |

- Matching frames on pitch, three resonances and level left the missed voices 2.15 dB below the detected group across 230 matches and 0.10 dB above nearby medium across 532. Matching against all 29 nearby controls gave +0.01 dB. The much smaller differences against medium do not prove equivalence.
- A separate comparison matched each speaker pair independently. With at least three eligible frames per pair, the eight misses each had a lower median gap than their matched detected counterparts. A nested mean across frames, counterparts and missed speakers decomposes a −2.43 dB difference into −1.01 dB at H1 and +1.42 dB at H2 relative to H3–H12. The simulated microphone gave −0.13 and +1.65 dB after rematching.
- Three missed voices with identical votes had corrected gaps from 1.73 to 10.59 dB. Among the 18 on the light side, only two recordings lasted at least ten seconds. Both show a prominent first harmonic, yet only one was detected. Three false light cases are all shorter than 3.5 seconds.
- The model reversed 176 of 522 distinct light-side versus nearby comparisons, including 32 of 117 when dropping any one vote preserved the side of 3.4 for both recordings. Corrected H1−H2 alone reversed only seven of those 117, but lost most of its advantage on a simulated mic. Using two votes per file to select pairs below 4 and the unused votes to determine order gave 69.8% for the cue and 69.6% for the model. The same test on the simulated path gave 67.3% and 71.0%. The cue performed worse on upper medium versus heavy. These are exploratory order checks across different voices. No new scores were fitted.
- The model was heavier than listeners for 18/18 light-side voices, and lighter for 32/38 heavy-side voices. Selecting by two votes and comparing with unused votes gave an extra shift toward neutral of +0.054 points on the light side (95% interval −0.129 to +0.221) and +0.316 on the heavy side (+0.113 to +0.495). Multiple choices from the same person stay together in the bootstrap. This motivates separate discussion of light and heavy penalties. It does not choose a multiplier.
- A rise of about three semitones during the same reading accompanied a median 1.36 dB rise in corrected H1−H2 on matched frames. Varying pitch alone on synthetic stimuli with a known source and reference resonances also moved the acoustic measure. Treating a high first harmonic as proof of lightness would risk confusing pitch, filter and source.
- In the [AVID](https://www.sciencedirect.com/science/article/pii/S0167639324000116) check, 309/381 substantial changes in a threshold-based electrical contact proxy followed the expected harmonic direction. When pitch and the contact proxy moved in opposite directions, this fell to 9/48 comparisons from 13 people. On local pitch-matched windows, the extra information beyond a within-pair shuffle varied greatly between AVID and [PTDB-TUG](https://www.spsc.tugraz.at/databases-and-tools/ptdb-tug-pitch-tracking-database-from-graz-university-of-technology.html). Neither electrical occupancy nor spectral contrast is an open quotient or listener score.

The local report gives additional sensitivity checks, the continuous model-versus-listener plot, individual votes, uncertainty estimates, and all 48 original and controlled spectrogram sheets. It also documents [VocalSet](https://zenodo.org/records/1203819), [VTR](https://www.microsoft.com/en-us/research/publication/a-database-of-vocal-tract-resonance-trajectories-for-research-in-speech-processing/) and the [Berkeley teacher examples](https://berkeley-speech-group.github.io/VersatileVoiceDataset/). Repeated frames, synthetic copies and repeated model estimates are never counted as independent people.

## Reproduce from the prepared bench

From tools/weight-bench on the original Windows bench with its existing audio and caches, run the following command.

    python -B train047/study/run47.py

For the page and tests only, use the saved study tables and figures.

    python -B train047/study/run47.py --report-only

The runner uses the path and offline settings from train046/pipeline46.py. It launches only the named analysis scripts in this directory and checks SHA-256 snapshots of the vote table and frozen inputs. It does not call any training stages. The tests check keys, side selection, frame matching, acoustic controls, a synthetic pitch sweep, link targets and image integrity. With Node installed, the speaker picker runs against a minimal local DOM stub.

Inputs are the local vi.tsv and LibriTTS-R WAVs, archived 0.4.6 scores, light-study spectra and atlas, ten saved speaker-held-out prediction arrays, AVID and PTDB pulse caches, VTR data, VocalSet and teacher caches, and the prepared source47 source2 and base feature arrays. The external acoustic cache can be regenerated from the local archives. Generating the PNG plates uses Segoe UI. No assets are fetched. Output, per-file tables and images stay in ignored obj/weight047/study and refer to original atlas PNGs in obj/weight046/light-study. Source audio, private recordings, per-speaker data and model checkpoints are excluded from Git.
