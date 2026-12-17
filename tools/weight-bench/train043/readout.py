"""Reproducible, lower-capacity speech readouts with separate nuisance penalties."""
from pathlib import Path
import sys
import argparse

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent / 'obj/weight043'


def pack():
    # Use the same feature assembly as the neural models inside the kit runtime.
    import full
    d, x, f0, ids, stress = full.prepare()
    assert len(ids) == 130
    np.savez(ROOT / 'matrix.npz', x=x[264:], f0=f0, stress=stress)


def kernels(z, n, acoustic_only=False):
    blocks = {}
    widths = [22, 160, 192, 1536, 1536]
    for name, x in zip(['aux','mel','cam','early','audio'], np.split(z, np.cumsum(widths)[:-1], axis=1)):
        if acoustic_only and name == 'early':
            break
        std = x[:n].std(0).clip(.01)
        v = ((x - x[:n].mean(0))/std).clip(-5., 5.)
        # Include linear response and a broad Gaussian kernel.
        gram = (v @ v.T)/v.shape[1]
        sq = np.diag(gram)
        rbf = np.exp(gram - .5*(sq[None, :] + sq[:, None]))
        blocks[name] = .7*gram + .3*rbf
    if acoustic_only:
        return {'acoustic': (blocks['cam']+blocks['mel']+blocks['aux'])/3}
    low = (blocks['early']+blocks['audio'])/2
    general = (blocks['cam']+blocks['mel']+blocks['aux'])/3
    return {'audio':blocks['audio'], 'early':blocks['early'], 'engine':blocks['aux'],
            'pooled':low, 'acoustic':general, 'combined':.6*low+.4*general}


def coefficients(n, strength):
    # First n rows are two paths per speaker, followed by three vocoded variants.
    m = n//2
    ref = np.arange(m)*2
    base = n + 3*np.arange(m)
    mat = np.zeros((n+m+2*m, n+3*m))
    mat[:n, :n] = np.eye(n)
    for k, (i, j, factor) in enumerate([(ref, ref+1, 2.), (base, base+1, strength),
                                          (base, base+2, strength)]):
        r = n + k*m + np.arange(m)
        mat[r, i], mat[r, j] = factor**.5, -factor**.5
    return mat


def solve(gram, tr, y, long, amount, balance, contrasts=None):
    n = len(tr)
    m = n + 3*n//2
    op = coefficients(n, amount)
    zone = np.digitize(y, [.4, .6])
    w = (n / (3*np.bincount(zone)[zone]))**balance
    w *= np.where(long, 1., .8)
    w /= w.mean()
    op[:n] *= np.sqrt(w[:, None])
    if contrasts is not None:
        # Extra squared error of the predicted differences between training voices.
        op[:n, :n] = np.linalg.cholesky(np.diag(w) + contrasts).T
    design = op @ gram[:m, :m] @ op.T
    target = np.column_stack([y, np.eye(3)[zone], np.ones(n)])
    rhs = op[:, :n] @ target
    coef = np.linalg.solve(design + np.eye(m)*1.5, rhs)
    bias = (rhs[:, -1] @ coef[:, :-1])/(rhs[:, -1] @ coef[:, -1])
    dual = op.T @ (coef[:, :-1] - coef[:, -1:] * bias)
    return bias + gram[m:, :m] @ dual


def experiment(repeats):
    import pandas as pd
    import evaluate as ev
    from probes import metrics, stable_labels
    from iterations import changes
    d = ev.corpus()
    with np.load(ROOT / 'matrix.npz') as data:
        x = data['x'].astype(float)
        f0 = data['f0'].astype(float)
        stress = data['stress'].astype(float)
    stable, votes = stable_labels()
    long = d['seconds'][264:524:2] >= 10
    scores, seen = {}, np.zeros(len(x) + len(stress))
    samples = np.vstack([x, stress])
    rng = np.random.default_rng(43300)
    for repeat in range(repeats):
        fold = d['fold'][264:524:2] if repeat == 0 else rng.permutation(np.arange(130) % 5)
        for k in range(5):
            tr = np.flatnonzero(np.repeat(fold != k, 2))
            held = np.flatnonzero(np.repeat(fold == k, 2))
            test = np.r_[held, np.arange(260, len(samples))]
            assert not set(tr//2) & set(held//2)
            synthetic = f0[tr[::2]//2].reshape(-1, x.shape[1])
            z = np.vstack([x[tr], synthetic, samples[test]])
            seen[test] += 1
            for name, gram in kernels(z, len(tr)).items():
                for amount, balance in [(0.,1.), (4.,1.), (4.,.5)]:
                    pred = solve(gram, tr, d['y'][264+tr], long[tr//2], amount, balance)
                    key = f'{name}-{amount:g}-{balance:g}'
                    scores.setdefault(key, np.zeros((len(samples), 4)))[test] += pred
        print('partition', repeat+1, flush=True)
    assert (seen[:260]==repeats).all() and (seen[260:]==5*repeats).all()
    results, private, estimates = [], [], {}
    for key, raw in scores.items():
        p = raw / seen[:, None]
        estimates[key] = p
        for label, amount in [('direct',0.), ('mild',.25), ('wide',.5)]:
            # Adjust the decision only. Keep the underlying rating estimate for MAE.
            center = .5
            v = np.clip(center + (1+amount)*(p[:, 0]-center), 0., 1.)
            decision = np.digitize(v, ev.EDGES)
            flip = np.sum(np.clip(decision[:260:2], 1, 3) != np.clip(decision[1:260:2], 1, 3))
            name = key+'-'+label
            for mic in range(2):
                use = np.arange(mic, 260, 2)
                results.append(dict(model=name, mic=mic, flips=flip,
                                    **metrics(votes.mean(1), p[use, 0], decision[use], long, stable)))
            tt = ev.devices({'source':d['source'][524:]}, name, v[260:292], decision[260:292])
            private.append(dict(**tt, **changes(v[292:])))
    folder = ROOT / f'readout-{repeats}'
    folder.mkdir(exist_ok=True, parents=True)
    np.savez(folder / 'scores.npz', **estimates)
    pd.DataFrame(private).to_csv(folder / 'devices.csv', index=False, float_format='%.6f')
    pd.DataFrame(results).to_csv(folder / 'speech.csv', index=False, float_format='%.6f')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--pack', action='store_true')
    parser.add_argument('--repeats', type=int, default=5)
    args = parser.parse_args()
    if args.pack:
        pack()
    else:
        experiment(args.repeats)
