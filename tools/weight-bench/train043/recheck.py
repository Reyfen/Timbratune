"""Repeat the content-held-out experiment with new splits and initializations."""
from pathlib import Path
import sys
import time
import os
from itertools import combinations

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import heldout
import learn as base


def main():
    torch.set_num_threads(2)
    d = base.read(base.CORPUS)
    feats = heldout.richer(d, base.summaries(d))
    run = base.OUT / 'cross/recheck'
    run.mkdir(exist_ok=True, parents=True)
    tag = base.key([Path(__file__), Path(heldout.__file__), Path(base.__file__), base.CORPUS,
                    base.BASE / 'train042/app/dataset.py'])
    for a, b in combinations(range(1, 7), 2):
        out = run / f'{a}-{b}.npz'
        if out.exists():
            with np.load(out) as z:
                if str(z['tag']) == tag:
                    continue
        start = time.monotonic()
        estimated = np.full((4, 22, 2), np.nan)
        epochs = []
        # Every seed is also an independent partition. All six songs by one
        # singer and both views of each take stay in one fold.
        for j, seed in enumerate((2213, 3809, 4507, 7919)):
            rng = np.random.default_rng(seed)
            fold = np.r_[np.repeat(rng.permutation(np.arange(22) % 5), 12),
                         np.repeat(rng.permutation(np.arange(130) % 5), 2), np.full(32, -1)]
            for k in range(5):
                people, scores, epoch = heldout.fit(dict(d, fold=fold), feats, 'richer', k, seed, a, b)
                assert np.isnan(estimated[j, people]).all()
                estimated[j, people] = scores
                epochs.append(epoch)
        assert np.isfinite(estimated).all()
        elapsed = time.monotonic() - start
        with out.with_suffix('.tmp').open('wb') as f:
            np.savez(f, tag=tag, scores=estimated, epochs=epochs, seconds=elapsed)
        os.replace(out.with_suffix('.tmp'), out)
        print(a, b, len(epochs), 'fits %.2fs' % elapsed)


if __name__ == '__main__':
    main()
