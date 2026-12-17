"""Additional same-singer validation with speech specialists tested on unseen songs."""
from itertools import combinations
from pathlib import Path
import sys
import argparse
import time
import os

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn as base
import full


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('methods', nargs='+', choices=full.METHODS)
    parser.add_argument('--target', choices=['thick','thin','dual'], default='thick')
    args = parser.parse_args()
    torch.set_num_threads(2)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.2)
    d, x, f0, ids, stress = full.prepare()
    sources = [Path(__file__), Path(full.__file__), Path(base.__file__), base.CORPUS,
               base.BASE / 'train042/app/dataset.py']
    if args.target != 'thick':
        sources.append(base.OUT / 'thin.npy')
        thin = np.load(sources[-1])
        assert thin.shape == d['y'].shape and np.isfinite(thin).all()
    tag = base.key(sources)
    for method in args.methods:
        prefix = 'full' if args.target == 'thick' else args.target
        run = base.OUT / 'cross' / (prefix+'-'+method)
        run.mkdir(exist_ok=True, parents=True)
        for a, b in combinations(range(1, 7), 2):
            out = run / f'{a}-{b}.npz'
            if out.exists():
                with np.load(out) as z:
                    if str(z['tag']) == tag:
                        continue
            start = time.monotonic()
            estimated = np.full((4, 22, 2), np.nan)
            epochs = []
            for j, seed in enumerate((2213, 3809, 4507, 7919)):
                rng = np.random.default_rng(seed)
                fold = np.r_[np.repeat(rng.permutation(np.arange(22) % 5), 12),
                             np.repeat(rng.permutation(np.arange(130) % 5), 2), np.full(32, -1)]
                for k in range(5):
                    uses_title = np.isin(d['take'], [a, b])
                    # All rated speech remains eligible. The personal set never
                    # participates, even as a normalization reference.
                    keep = (d['source'] == 1) | ((d['source'] == 0) & (uses_title == (fold == k)))
                    keep |= d['source'] == 2
                    part = {key: values[keep] for key, values in d.items()
                            if key in ['person','seconds','take','device','source','y','spread']}
                    part['fold'] = fold[keep]
                    assert not np.isin(part['take'][(part['fold'] >= 0) & (part['fold'] != k)], [a,b]).any()
                    if args.target != 'thick':
                        # Align reverse thin ratings to the thickness scale on
                        # training singers alone. Preserve the speech targets.
                        song = part['source'] == 0
                        train = song & (part['fold'] != k) & (part['fold'] != (k+1)%5)
                        tune = song & (part['fold'] != k)
                        low, high = thin[keep], part['y']
                        scale = high[train].std()/low[train].std()
                        inverted = high[train].mean() - (low[tune]-low[train].mean())*scale
                        w = .5 if args.target == 'dual' else 1.
                        high[tune] = ((1-w)*high[tune] + w*inverted).clip(0, 1)
                    batch = full.arrays(part, x[keep], f0, ids, stress, k, 1, full.METHODS[method][0], device)
                    result = full.fit(batch, method, k, seed, device)[0]
                    use = part['source'][result[0]] == 0
                    test = result[0][use]
                    people = part['person'][test][::4]
                    assert np.array_equal(part['take'][test], np.tile([a, a, b, b], len(people)))
                    pred = result[1][use, 0].reshape(-1, 2, 2)
                    assert np.isnan(estimated[j, people]).all()
                    estimated[j, people] = pred[:, 0] - pred[:, 1]
                    epochs.append(result[-2])
            assert np.isfinite(estimated).all()
            elapsed = time.monotonic() - start
            with out.with_suffix('.tmp').open('wb') as f:
                np.savez(f, tag=tag, scores=estimated, epochs=epochs, seconds=elapsed)
            os.replace(out.with_suffix('.tmp'), out)
            print(method, a, b, len(epochs), 'fits %.2fs' % elapsed)


if __name__ == '__main__':
    main()
