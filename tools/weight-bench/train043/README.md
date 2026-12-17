# Weight lab 0.4.3

**Research only.** [Findings and limitations](RESULTS.md) · [Earlier 0.4.2 setup](../WEIGHTLAB.md) · [0.4.1 methodology](../ACCURACY.md)

## Two local recordings

On the prepared Windows PC, drop two WAV or FLAC files onto [COMPARE.cmd](COMPARE.cmd). For explicit ordering, run this from `tools/weight-bench` in PowerShell.

    .\train043\COMPARE.cmd "first.wav" "second.wav"

The second file is the attempt being compared with the first. The tool reads audio from files. It does not record, play audio, or call a hosted inference service. Shorter than ten seconds gets a warning. A full file can take seconds or longer to analyze, including model startup. This is a private research tool with local checkpoints. It does not change TimbraTune, its settings or its recordings.

The absolute estimate uses three families of features, namely measurements from 0.4.0, log Mel spectral summaries and a frozen CAM++ voice representation. A regularized regression fits the 130 rated speech clips with inverse range frequency weights. A penalty encourages the same answer on the original and a simulated mic. The five provisional ranges are read from a 0–1 score. Light and very light share one broad range, and heavy and very heavy share another.

The relative comparison gives equal weight to the earlier 0.4.1 estimate and a neural network estimate in listener points. The neural network uses the same three feature families plus early WavLM features. The two estimates answer different questions. Two takes can stay in the same broad range while shifting measurably. The absolute predictor is especially weak on light speech and across attempts by one speaker. Never interpret a middle label as proof that an attempt failed.

The tester suggests a direction only if the two estimates agree, their average is at least 0.20 listener points from zero and a third, pitch-controlled network supports that direction by at least 0.10 points. These cutoffs are exploratory. Uncertainty means there is too little evidence to recommend a direction. It does not imply the voice stayed the same.

The offline research tool fits its absolute estimator on all rated speech and averages the available speaker-fold neural models for new inputs. Its new-file predictions are distinct from the evaluation protocol. Never count them as held-out results on the training corpus. The strict comparison experiment also withholds the two songs in every evaluated pair.

## Reproduce locally

The existing research PC has the data. Use the same 64-bit Python 3.11 bench environment as [the earlier experiments](../README.md) with the trained and merged [0.4.2 kit](../WEIGHTLAB.md). Keep the original data inputs and staged features together. Run from `tools/weight-bench`.

    python -B train043/local.py
    python -B train043/local.py --reports
    python -B train043/local.py --train

The first command runs protocol tests, checks predictions and regenerates the small verification tables. The second rebuilds report tables and the four local comparison charts in `obj/weight043/speech.html` from stored results and the speech pair experiment. The third runs the suite on this PC and then regenerates reports. Completed folds are reused. The runner reads the current run IDs from `obj/weight043/runs.json` after a training run and has defaults for the original experiment. Set `TT_FULL_RUN` to the new full run ID when using COMPARE.cmd with a rebuilt model. For a new corpus or extractor, use a fresh private build directory and regenerate all features. The caches include identifiers and voice representations. Keep all of `obj/` private.

The kit Python handles the training scripts, and regular bench Python runs the audio and statistics stages. Local frozen-model inference adds the two package directories below to that process only. The runner sets the model library to offline mode. It uses no second PC.

### Additional inputs for a rebuild

- The primary labeled sources remain [LibriTTS-VI](https://github.com/sony/LibriTTS-VI) and [SDVED-TDA](https://github.com/NYCU-Perceptual-Signal-Processing-Lab/APSIPA_2026). Only human ratings enter the benchmark. The [LibriTTS-VI paper](https://www.isca-archive.org/interspeech_2026/ohmura26_interspeech.pdf) distinguishes manual annotations from inferred ones. See the [earlier data credits](../train042/MODELS.md) for recording and model sources.
- [EARS](https://github.com/facebookresearch/ears_dataset) regular speech recordings from the existing local bench supply virtual controls. No weight label is assigned to them. Recordings, derived features and trained weights stay on the research PC.
- [Microsoft WavLM Base Plus](https://huggingface.co/microsoft/wavlm-base-plus/tree/4c66d4806a428f2e922ccfa1a962776e232d487b) is frozen. Place the pinned revision's `config.json` and `pytorch_model.bin` under `obj/weight043/wavlm`, naming the latter `model.bin`. The loader checks SHA-256 `3bb273a6ace99408b50cfc81afdbb7ef2de02da2eab0234e18db608ce692fe51` and loads only the expected weights. The [model card](https://huggingface.co/microsoft/wavlm-base-plus) lists Libri-Light pretraining. Speaker holdouts apply to our supervised fits. Overlap with external unsupervised pretraining is unknown.
- The private Python package directory contains Transformers 4.53.3, tokenizers 0.21.4, huggingface-hub 0.33.4, safetensors 0.5.3, regex 2024.11.6, tqdm 4.67.1 and colorama 0.4.6. PyTorch 2.7.1 with CUDA 11.8 is reused from the local 0.4.2 runtime. No dependencies are linked into the app.

    python -m pip install --only-binary=:all: --no-deps --target obj/weight043/packages transformers==4.53.3 tokenizers==0.21.4 huggingface-hub==0.33.4 safetensors==0.5.3 regex==2024.11.6 tqdm==4.67.1 colorama==0.4.6

## What each experiment covers

| Entry point | Purpose |
|---|---|
| [learn.py](learn.py), [sequence.py](sequence.py) | Compare pooled and split estimators, small and residual temporal networks, self-attention, and an acoustic side input. |
| [represent.py](represent.py), [full.py](full.py) | Freeze 94,381,936 WavLM parameters. Train prediction layers using the initial or early hidden states, optionally using five separate input branches. |
| [intervene.py](intervene.py), [robust.py](robust.py) | Generate matched pitch interventions on training speakers. Compare consistency penalties, projection and extra tail weighting. |
| [anchors.py](anchors.py), [references.py](references.py) | Cross-speaker comparisons against 78 training references per fold, with numerical and rank-based estimates. |
| [heldout.py](heldout.py), [recheck.py](recheck.py), [cross_full.py](cross_full.py) | Exclude test singers and both songs from training and validation. Repeat with new partitions and alternate listener targets. |
| [probes.py](probes.py), [readout.py](readout.py), [low_capacity.py](low_capacity.py) | Fit lower-capacity speech predictors. Compare raw, broader and pitch-protected decisions on the same held-out speakers. |
| [controls.py](controls.py), [sections.py](sections.py), [practice.py](practice.py), [paired_mics.py](paired_mics.py) | Test long speech under controlled changes, compare 12 and 24 seconds to the whole recording, and try paired-device correction. |
| [matched_speech.py](matched_speech.py), [transfer_check.py](transfer_check.py), [margins.py](margins.py) | Hold out both readers, train with pitch counterexamples, test transfer to singers, and compare the size of errors with listener disagreement. |
| [evidence.py](evidence.py), [guard.py](guard.py), [verify.py](verify.py) | Track evidence for direction, abstentions, severe mistakes, confidence intervals, fold coverage and training times. |

The tests use different data partitions for different questions. Avoid comparing a speech-only cross-speaker fit directly with a same-person song comparison. Do not mix the speech and singing rating units. The acoustic score is an experimental proxy for listener-rated thickness. It cannot diagnose a person's physiology, open quotient, identity or technique.
