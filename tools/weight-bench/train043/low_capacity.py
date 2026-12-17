"""Audit pitch protection vs light recall. Same 10 partitions for each model."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from probes import metrics, stable_labels
from iterations import changes
from readout import ROOT, kernels, solve

AMOUNTS = (0., .125, .5, 1., 4.)


def practice():
    # Identical feature layout to learn.summaries and full.prepare, without torch.
    rows = []
    for i in range(8):
        for j in range(4):
            for w in range(4):
                with np.load(ROOT / 'sections' / f'{i}_{j}_{w}.npz') as raw:
                    h = raw['representation'].astype('f')
                    x = raw['mel'].astype('f')
                    energy = x.mean(axis=1)
                    x = x[energy >= np.quantile(energy, .25)]
                    x -= x.mean(axis=1, keepdims=True)
                    aux = raw['aux'].mean(0)
                    aux[0] = np.log2(max(40., aux[0]))
                    rows.append(np.r_[aux, x.mean(0), x.std(0), raw['cam'],
                                      h[:, 1:4].mean(1).mean(0), h[:, 0].mean(0)])
    return np.stack(rows)


def run(repeats):
    d = ev.corpus()
    with np.load(ROOT / 'matrix.npz') as data:
        x = data['x'].astype(float)
        f0 = data['f0'].astype(float)
        stress = data['stress'].astype(float)
    stable, votes = stable_labels()
    long = d['seconds'][264:524:2] >= 10
    samples = np.vstack([x, stress, practice()])
    seen, preds = np.zeros(len(samples)), {}
    rng = np.random.default_rng(43300)
    for repeat in range(repeats):
        fold = d['fold'][264:524:2] if not repeat else rng.permutation(np.arange(130) % 5)
        for k in range(5):
            tr = np.flatnonzero(np.repeat(fold != k, 2))
            held = np.flatnonzero(np.repeat(fold == k, 2))
            assert not set(tr//2) & set(held//2)
            test = np.r_[held, np.arange(260, len(samples))]
            synthetic = f0[tr[::2]//2].reshape(-1, x.shape[1])
            z = np.vstack([x[tr], synthetic, samples[test]])
            seen[test] += 1
            base = kernels(z, len(tr))
            for name in ('acoustic', 'combined'):
                for amount in AMOUNTS:
                    pred = solve(base[name], tr, d['y'][264+tr], long[tr//2], amount, 1.)[:, 0]
                    key = f'{name}-{amount:g}'
                    preds.setdefault(key, np.zeros(len(samples)))[test] += pred
        print('partition', repeat+1, flush=True)
    assert (seen[:260]==repeats).all() and (seen[260:]==repeats*5).all()
    results, private, estimates, recordings = [], [], {}, {}
    for key, raw in preds.items():
        p = raw / seen
        estimates[key] = p
        dec = np.digitize(p, ev.EDGES)
        flip = np.sum(np.clip(dec[:260:2], 1, 3) != np.clip(dec[1:260:2], 1, 3))
        for mic in range(2):
            use = np.arange(mic, 260, 2)
            results.append(dict(model=key, mic=mic, flips=flip,
                                **metrics(votes.mean(1), p[use], dec[use], long, stable)))
        tt = ev.devices({'source':d['source'][524:]}, key, p[260:292], dec[260:292])
        private.append(dict(**tt, **changes(p[292:662])))
        recordings[key] = np.column_stack([p[662:].reshape(32, 4), p[260:292]]).reshape(8, 4, 5)
    folder = ROOT / f'low-{repeats}'
    folder.mkdir(exist_ok=True, parents=True)
    np.savez(folder / 'scores.npz', **estimates)
    np.savez(folder / 'sections.npz', **recordings)
    pd.DataFrame(private).to_csv(folder / 'devices.csv', index=False, float_format='%.6f')
    pd.DataFrame(results).to_csv(folder / 'speech.csv', index=False, float_format='%.6f')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repeats', type=int, default=10)
    run(parser.parse_args().repeats)
