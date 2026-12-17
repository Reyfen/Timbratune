# Weight Lab 0.4.2

[Model and evaluation notes](train042/MODELS.md) · [Second PC instructions](train042/READ-FIRST.txt) · [Queue settings](train042/plan.json)

The portable kit is a private experiment for two Windows PCs. Only the build and training source belongs in Git. The resulting ZIP includes derived features, labels, a complete Python and CUDA PyTorch runtime and the first PC's selected checkpoints. It contains no waveform files. The features, predictions and weights may still carry voice information. Use only on the owner's PCs.

## What to run

Extract the entire transfer ZIP and run START.cmd. This uses the remote queue and merges its results with the included RETURN-local.zip. The result to bring back is results/RETURN-remote.zip. On the first machine place that file beside the staged MERGE.cmd in obj/kit-build/WeightLab and run MERGE.cmd. For the default plan the same pooled report is already available in results/RESULTS.txt on the second machine.

The split is by fits. Two random seeds and five speaker folds each run six models. The remote queue trains folds 0, 1 and 2, the local queue trains 3 and 4. Each model sees only the corresponding training group. No trained fold depends on weights from another machine. The estimators reuse 0.4.0 frame measurements and the CAM++ representation from 0.4.1. The independent model and student use only the Mel sequence. No live engine or overall gender model is included.

## Rebuild on the research machine

Requires the original local inputs from [the historical bench](README.md) and [the accuracy experiments](ACCURACY.md), including the .NET probes, six song files, reading subset, cached embeddings, rating tables and 32 TT captures. Run in tools/weight-bench. The embedded runtime and packages are for the exported trainer only.

Stage a clean obj/kit-build folder for each new corpus or extractor. The preparation step reuses feature files by recording key. Do not mix builds. Store [Python 3.11.9 embeddable x64](https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip) and the [official PyTorch 2.7.1 CUDA 11.8 Windows CPython 3.11 wheel](https://download.pytorch.org/whl/cu118/torch/) at that location. stage_runtime.py checks both SHA-256 hashes. Set TT_CRT to the installed Microsoft Visual C++ x64 app-local redistributables directory if different from the default. Use Windows Python 3.11 x64 for the build.

    $env:OPENBLAS_NUM_THREADS="1"
    $env:OMP_NUM_THREADS="1"
    $env:PYTHONPATH="$pwd;$pwd/obj/arrow"
    python -m pip download --only-binary=:all: --dest obj/kit-build/deps numpy==1.26.4 filelock==3.18.0 typing-extensions==4.14.1 sympy==1.14.0 networkx==3.4.2 jinja2==3.1.6 fsspec==2025.5.1 markupsafe==3.0.2 mpmath==1.3.0
    python -B train042/stage_runtime.py
    python -B train042/prepare.py
    python -B train042/pack_data.py
    python -B train042/bundle.py runtime
    python -B train042/bundle.py pack
    & ./obj/kit-build/WeightLab/TRAIN-LOCAL.cmd

Copy the resulting results/<experiment id>/RETURN-local.zip to obj/kit-build/WeightLab/RETURN-local.zip and run the pack command again. Confirm the local archive's index matches the experiment identifier. The ZIP is built in obj/kit-build. Keep the locally prepared version with all scripts, data and settings for merging. A future change to any app or training data file requires regenerating the local share. Never copy a previous training result into an unrelated experiment.

## Verification

Extract the ZIP into obj/kit-build/Test PC so it contains a fresh WeightLab subdirectory. Run TEST.cmd there. The optional builder-side command below is only for this disposable copy. It tests a reduced schedule, requests a pause during training, resumes on CPU, exports validated results and verifies the 262-record merge. It restores the default plan on exit. Keep these short validation outputs separate from experimental results.

    python -B train042/test_transfer.py

A checkpoint is written at each epoch. Resume restores parameters, optimizer, training history and validation selection. The program loads only state dictionaries from its own working directories. The merger reads numeric predictions from the two result archives without extracting or deserializing their model weights. A distinct experiment identifier prevents combining different training settings, datasets and code. Check the console and results/training.log on failure.
