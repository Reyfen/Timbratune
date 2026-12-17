# Weight Lab 0.4.2

This private experiment tests five ordered bands of perceived vocal thickness. It has no overall gender classifier. The primary output is one prediction per complete recording. The same file captured by different microphones is a check on the measurement.

## Inputs and learned corrections

Every file contributes all its 12-second windows, including the final part. Acoustic and spectral summaries are aligned on this timeline. Windows contain up to 96 time steps. Each step averages 80 log-Mel values from overlapping 25 ms frames at 16 kHz. Window padding is masked. All windows of an attempt contribute to the same loss. The reference algorithms are 0.3.2 at b109597 and 0.4.0 at 26913ec. From the 0.4.1 experimental branch we reuse the frozen 192-value CAM++ representation. CAM++ summarizes selected speech regions from the recording. The spectral path covers the full file.

| Stage | Learned layers | Parameters | Role |
|---|---|---:|---|
| Channel | Dense 160 → 192 → 128 → 80 | 66,576 | Predict a correction to mean spectral shape using paired original and degraded data. |
| Reliability | Temporal convolutions 80 → 64 → 32, local mask and 86 → 48 → 1 | 36,194 | Weight frames affected by injected spectral disruption and windows where 0.4.0 drifts. |
| Perceptual | Dense 375 → 192 → 64 → 6 | 85,446 | Combine corrected spectral statistics, 22 measurements from 0.4.0, reliability and CAM++ features. |
| Independent | Four dilated temporal convolutions 80 → 128 → 160 → 192 → 192, attention, dense 384 → 128 → 6 | 542,695 | Estimate from the entire Mel sequence without CAM++ or app metrics. |
| Fusion | Dense 35 → 48 → 16 → 6 | 2,742 | Combine two frozen estimators, 0.4.0 measurements and predicted reliability. |
| Student | Three temporal convolutions 80 → 32 → 40 → 48, attention, dense 96 → 40 → 6 | 33,175 | Learn from listener labels plus the fusion model's softened output using Mel input alone. |

The student needs about 130 KiB of FP32 parameters. Later it can accumulate attention-weighted first and second moments across completed windows. The frontend and engine latency still need measurement. Neither quantization nor app integration is part of this test.

## Evaluation

- 132 full songs from 22 singers and 130 spoken clips from 130 readers each have a second, simulated microphone version with channel coloration, reflection, distance changes and 20 dB SNR. These versions inherit the original rating. The paired inputs share a fold. The 16 spoken samples of at least ten seconds are reported separately. Short speech receives 35% base loss weight. Many speech examples are short and there are no repeated rated speech attempts from the same person.
- The 32 TT captures are exclusively for evaluation. Two intended heavy readings and four intended light readings make eight contrasts per mic. All eight readings, including two other people, provide 28 pairs for checking four-mic consistency. Takes 0 and 1 are the preferred small-size light attempts, regular and breathy. Takes 2–5 are extra-high small light, high large light, high large heavy and low small heavy. Takes 6 and 7 are the other two readers. Devices 0–3 are USB, relay, headset and webcam. The labels describe intentions. They do not establish perceptual accuracy.
- Test fold k and validation fold (k + 1) modulo 5 are excluded from fitting. Scaling is fitted on training inputs. All songs from a singer stay together. The same song titles occur across singers. Comparisons here have a different split from the earlier 0.4.1 study that also withheld song titles. Two seeds reduce fit variability. Predictions are averaged per recording before counting it. All TT observations stay outside training, validation and normalization.
- Original and simulated ratings are mapped to 0–1 by rescaling the published 1–10 thickness and reversed 1–7 speech ratings. The settings 0.30, 0.40, 0.60 and 0.70 are **provisional** cut points. Very light and very heavy mean the two ends of this proxy scale. No listener directly annotated excessive lightness or heaviness. Extremes may have very few examples. Confidence is uncalibrated.
- A soft label loss plus expected error cost emphasizes severe mistakes. The penalty for light vs heavy is five times the adjacent cost. A sixth output estimates continuous thickness. Training includes a within-singer ordering term weighted by listener difference. Higher speech rater disagreement widens the target and reduces the sample weight. Fusion stacking uses base predictions on the same fit subset. Validation selects epochs and the test fold remains unseen. Check actual held-out gains for overfitting.
- Read ranges.csv and confusion.csv first. Exact and two-or-more-band errors count recordings. Abs_rating_error uses original rating units. direction.csv compares order within each singer and isolates differences of at least one rating point. microphones.csv reports TT checks. complete.json per job includes held-out channel and reliability errors compared to no correction. The reliability targets are proxies for corruption and measurement drift. They do not demonstrate physiological contact, open quotient or plosive detection.
- The run uses AdamW, early stopping and gradient clipping. Each selected state dictionary and fold normalization is saved. The student is a candidate for a future phone experiment. Do not select it automatically when it loses to its teacher.

## Data and method credits

For private, noncommercial research on the owner's PCs only. Do not publish this package, inputs or trained weights. Recheck rights before reuse in a product.

- [SDVED-TDA](https://github.com/NYCU-Perceptual-Signal-Processing-Lab/APSIPA_2026) listener means and [CCMusic / SDVED](https://huggingface.co/datasets/ccmusic-database/acapella) singing features. The source audio card lists [CC BY-NC-ND 4.0](https://creativecommons.org/licenses/by-nc-nd/4.0/).
- [LibriTTS-VI](https://github.com/sony/LibriTTS-VI), Junki Ohmura, Yuki Ito, Emiru Tsunoo, Toshiyuki Sekiya and Toshiyuki Kumakura. Ratings under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) were reversed, averaged and normalized. [LibriTTS-R](https://www.openslr.org/141/) by Koizumi et al. (2023) provided speech features. The original waveform files and individual listener votes are excluded.
- Frozen features via [CAM++](https://github.com/modelscope/3D-Speaker) using a [pinned ONNX conversion](https://huggingface.co/csukuangfj/speaker-embedding-models/blob/7829dca2f727a909e19d85983779c16db91a8f98/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx). No CAM++ inference runtime is required for this prepared data.
- References for [grouped validation](https://scikit-learn.org/stable/modules/cross_validation.html#cross-validation-iterators-for-grouped-data), [statistics pooling](https://www.isca-archive.org/interspeech_2018/okabe18_interspeech.html), [distillation](https://docs.pytorch.org/tutorials/beginner/knowledge_distillation_tutorial.html) and [checkpoints](https://docs.pytorch.org/tutorials/beginner/saving_loading_models.html).
- Embedded Python 3.11.9, PyTorch 2.7.1 with CUDA 11.8 and NumPy 1.26.4. Package licenses and notices are under runtime and runtime/packages. The runtime includes app-local Microsoft Visual C++ libraries and CUDA libraries from the official PyTorch wheel. Wheel hashes are in runtime/sources.sha256.
