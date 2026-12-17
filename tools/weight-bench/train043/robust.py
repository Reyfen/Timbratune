"""Paired F0 interventions for training speakers only. Same validation and test folds."""
from pathlib import Path
import sys
import argparse
import time

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn as base
from check_controls import bundle

# F0 consistency strength, extra rare-speech influence, remove nuisance components.
VARIANTS = {'repeat': (0., 1., 0), 'gentle': (10., 1., 0), 'strong': (60., 1., 0),
            'project': (0., 1., 3), 'rare': (0., 2.5, 0), 'joint': (30., 2.5, 0),
            'focus': (30., 4., 0), 'remove': (0., 2.5, 3)}


def fit(d, x, f0, ids, stress, method, k, seed, rotate):
    tr, va, test = base.partitions(d, k, rotate=rotate)
    x, (mu, sd) = base.normalize(x, tr)
    tr_ids = np.isin(ids + 100, d['person'][tr])
    assert not np.isin(ids[tr_ids] + 100, d['person'][np.r_[va, test]]).any()
    assert tr_ids.sum() >= 65
    shifted = ((f0[tr_ids] - mu)/sd).clip(-5, 5)
    controls = ((stress - mu)/sd).clip(-5, 5)
    strength, rare, dim = VARIANTS[method]
    projection = np.empty((0, x.shape[1]), dtype='f')
    if dim:
        diff = (shifted[:, 1:] - shifted[:, :1]).reshape(-1, x.shape[1])
        projection = np.linalg.svd(diff, full_matrices=False)[2][:dim]
        x = x - (x @ projection.T) @ projection
        controls = controls - (controls @ projection.T) @ projection
    train, weights = base.targets(d, tr, 'cpu')
    valid, _ = base.targets(d, va, 'cpu', fit_weights=weights)
    # Balance the two tails without changing the meaning of the held-out ranges.
    y, w = train[:2]
    speech = train[6].bool()
    tail = torch.where(y < .4, rare, torch.where(y > .6, rare**.5, 1.))
    w[speech] *= tail[speech]
    w[speech] *= .5 / w[speech].sum()
    torch.manual_seed(seed + 1009*k)
    net = base.Table(x.shape[1], 1)
    opt = torch.optim.AdamW(net.parameters(), lr=.0025, weight_decay=.04)
    best, epoch = float('inf'), 0
    xt = torch.tensor(x, dtype=torch.float32)
    synthetic = torch.tensor(shifted, dtype=torch.float32)
    fit_x, val_x = xt[tr], xt[va]
    for step in range(1, 181):
        net.train()
        loss = base.objective(net(fit_x)[:, 0].sigmoid(), train)
        if strength:
            net.eval()  # Identical feature masks for the three paths, gradients still enabled.
            shifted_scores = net(synthetic).squeeze(-1).sigmoid()
            movement = (shifted_scores[:, 1:] - shifted_scores[:, :1]).square()
            loss = loss + strength * movement.mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        if step % 2:
            continue
        net.eval()
        with torch.no_grad():
            validation = float(base.objective(net(val_x)[:, 0].sigmoid(), valid))
        if not np.isfinite(validation):
            raise ArithmeticError('Nonfinite validation loss')
        if validation < best - 1.e-5:
            state = {n: v.detach().clone() for n, v in net.state_dict().items()}
            best, epoch = validation, step
        if step - epoch >= 30:
            break
    net.load_state_dict(state)
    with torch.no_grad():
        pred = net(xt[test]).sigmoid().expand(-1, 2).numpy()
        stress_pred = net(torch.as_tensor(controls, dtype=torch.float32)).sigmoid()[:, 0].numpy()
    return (test, pred, state, (mu, sd), epoch, best), stress_pred, projection


def inputs():
    d = base.read(base.CORPUS)
    v = bundle(shifted=True)
    table = lambda src: base.tabular(base.summaries(src), 'balanced')
    return d, table(d), table(v).reshape(len(v['speakers']), 3, -1), v['speakers'], table(bundle())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--trials', nargs='+', choices=VARIANTS, default=list(VARIANTS))
    parser.add_argument('--rotate', type=int, default=1, choices=range(1, 5))
    args = parser.parse_args()
    torch.set_num_threads(2)
    run = base.OUT / base.key([Path(__file__), Path(base.__file__), base.CORPUS,
                              base.HERE / 'intervene.py', base.HERE / 'check_controls.py',
                              base.HERE / 'controls.py', base.BASE / 'train042/app/dataset.py'])
    print('Local interventions', run)
    d, x, f0, ids, stress = inputs()
    print(len(ids), 'complete speech triplets')
    for method in args.trials:
        for seed in base.SEEDS:
            elapsed = 0.
            for k in range(5):
                folder = run / method / f'r{args.rotate}-{seed}-{k}'
                if (folder / 'out.npz').exists() and (folder / 'stress.npz').exists():
                    continue
                start = time.monotonic()
                result, pred, proj = fit(d, x, f0, ids, stress, method, k, seed, args.rotate)
                dt = time.monotonic() - start
                base.save_run(folder, *result, dt)
                np.savez(folder / 'stress.npz', prediction=pred, projection=proj)
                elapsed += dt
            print(method, seed, '%.1fs' % elapsed)


if __name__ == '__main__':
    main()
