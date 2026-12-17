"""Compare unseen speaking voices of similar pitch. Keep BOTH out together."""
from itertools import product
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from probes import metrics, stable_labels
from readout import ROOT, kernels, solve


def splits():
    # 31 balanced five-way partitions. Assign speakers to points in F5^3.
    # Each difference is perpendicular to six distinct directions up to scale.
    # Five points get a second speaker, so these five pairs share all 31 folds.
    points = np.array(list(product(range(5), repeat=3)))
    points = np.vstack([points, points[::25]])
    points = np.random.default_rng(43315).permutation(points)
    for direction in product(range(5), repeat=3):
        if next((v for v in direction if v), 0) == 1:
            yield points @ direction % 5


def contrasts(st, rating, mode):
    if mode == 'standard':
        return None
    diff = st[:, None] - st[None, :]
    gap = rating[:, None] - rating[None, :]
    if mode == 'matched':
        weight = np.exp(-.5 * (diff / 1.5)**2)
    elif mode == 'conflict':
        # Emphasize counterexamples to the shortcut "the lower voice is heavier".
        weight = (diff * gap > 0) * np.minimum(1., abs(gap)*6)
    else:
        raise ValueError(mode)
    np.fill_diagonal(weight, 0)
    degree = weight.sum(1)
    laplacian = (np.diag(degree) - weight) / degree.mean()
    # Compare like channels. The same row ordering is used for both microphones.
    return np.kron(laplacian, np.eye(2))


def trial():
    start = time.monotonic()
    d = ev.corpus()
    with np.load(ROOT / 'matrix.npz') as data:
        x = data['x'][:260, :374].astype(float)
        f0 = data['f0'][:, :, :374].astype(float)
    stable, votes = stable_labels()
    y = votes.mean(1)
    st = 12*x[::2, 0]
    long = d['seconds'][264:524:2] >= 10
    assert np.allclose(y, d['y'][264:524:2])
    a, b = np.triu_indices(130, 1)
    seen = np.zeros(len(a))
    configs = {'standard': ('standard', 0.), 'protected': ('standard', .5),
               'matched': ('matched', .5), 'conflict': ('conflict', .5)}
    scores = {key: np.zeros((130, 2)) for key in configs}
    gaps = {key: np.zeros((len(a), 2)) for key in configs}
    for r, group in enumerate(splits(), 1):
        for k in range(5):
            out = np.flatnonzero(group == k)
            train = np.flatnonzero(group != k)
            tr = np.flatnonzero(np.repeat(group != k, 2))
            test = np.flatnonzero(np.repeat(group == k, 2))
            pairs = np.flatnonzero((group[a] == k) & (group[b] == k))
            assert not np.isin(np.r_[a[pairs], b[pairs]], train).any()
            seen[pairs] += 1
            rows = np.vstack([x[tr], f0[train].reshape(-1, x.shape[1]), x[test]])
            # Only the first three feature blocks participate in this kernel.
            gram = kernels(rows, len(tr), acoustic_only=True)['acoustic']
            for name, (mode, amount) in configs.items():
                penalty = contrasts(st[train], y[train], mode)
                pred = solve(gram, tr, y[tr//2], long[tr//2], amount, 1., penalty)
                p = np.full((130, 2), np.nan)
                p[out] = pred[:, 0].reshape(-1, 2)
                scores[name][out] += p[out]
                gaps[name][pairs] += p[a[pairs]]-p[b[pairs]]
        if r % 5 == 0:
            print('partition', r, 'elapsed', round(time.monotonic()-start, 1), flush=True)
    assert r == 31 and np.sum(seen == 31) == 5 and np.sum(seen == 6) == len(a)-5
    folder = ROOT / 'pitch-pairs'
    folder.mkdir(exist_ok=True, parents=True)
    info = pd.read_csv(ev.BASE / 'obj/vi.tsv', sep='\t')
    key = info.wav_path.map(lambda path: Path(path).stem)
    noisy = pd.read_csv(ev.BASE / 'obj/noisy_vi.csv').set_index('rec_id').loc[key]
    base = {'032':np.column_stack([d['v032'][264:524:2], noisy.legacy]),
            '040':d['v040'][264:524].reshape(130, 2)}
    for name in configs:
        gaps[name] /= seen[:, None]
        scores[name] /= r
    for name, raw in base.items():
        gaps[name] = raw[a]-raw[b]
    assert all(np.isfinite(v).all() for v in gaps.values())
    np.savez(folder / 'gaps.npz', **gaps)
    np.savez(folder / 'scores.npz', **scores)
    gap = 6*(y[a] - y[b])
    pitch = st[a]-st[b]
    large = abs(gap) >= 1.-1.e-6
    close = abs(pitch) <= 1.
    masks = dict(all=large, matched=large & close, opposed=large & ~close & (gap*pitch>0),
                 aligned=large & ~close & (gap*pitch<0), stable=large & close & stable[a] & stable[b])
    pairs, absolute = [], []
    for mic in range(2):
        for name, values in gaps.items():
            right = values[:, mic]*gap > 0
            for key, use in masks.items():
                pairs.append(dict(method=name, mic=mic, subset=key, n=use.sum(),
                                  speakers=len(np.unique(np.r_[a[use], b[use]])),
                                  right=right[use].sum(), pct=100*right[use].mean()))
        for name, values in scores.items():
            p = values[:, mic]
            absolute.append(dict(method=name, mic=mic, **metrics(y,p,np.digitize(p, ev.EDGES),long,stable)))
    tab = pd.DataFrame(pairs)
    tab.to_csv(folder / 'pairs.csv', index=False)
    report = pd.DataFrame(absolute)
    report.to_csv(folder / 'speech.csv', index=False)
    print(tab.pivot(index='method', columns=['mic','subset'], values='right'))
    print(tab.groupby('subset').n.first())
    print(report[['method','mic','light','false_light','right','reverse','mae']].to_string(index=False))
    print('Elapsed', round(time.monotonic()-start, 1))


if __name__ == '__main__':
    trial()
