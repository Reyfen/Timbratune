"""Cross both held-out singer and held-out content for the neural pair test."""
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


def richer(d, features):
    rows = []
    for i in range(len(d['y'])):
        a = np.load(base.OUT / 'features' / f'{i:03d}.npy').astype('f')
        h = a[:, 1:4].mean(1)
        rows.append(h.mean(0))
    return dict(features, cam=np.column_stack([features['cam'], rows]))


def select_records(d, a, b, k):
    train, val, test = base.partitions(d, k)
    exclude = (d['source'] == 0) & np.isin(d['take'], [a, b])
    train, val, test = train[~exclude[train]], val[~exclude[val]], test[exclude[test]]
    assert not set(d['take'][test]) & set(d['take'][np.r_[train, val]])
    assert not set(d['person'][test]) & set(d['person'][np.r_[train, val]])
    assert (d['source'][train] < 2).all() and (d['source'][val] < 2).all()
    assert len(test) == 4*len(set(d['person'][test]))
    return train, val, test


def fit(d, features, method, k, seed, a, b):
    tr, va, test = select_records(d, a, b, k)
    x, _ = base.normalize(base.tabular(features, 'balanced'), tr)
    xt = torch.tensor(x, dtype=torch.float32)
    train, weights = base.targets(d, tr, 'cpu')
    valid, _ = base.targets(d, va, 'cpu', fit_weights=weights)
    torch.manual_seed(seed + 1009*k)
    net = base.Table(x.shape[1], 1)
    opt = torch.optim.AdamW(net.parameters(), lr=.0025, weight_decay=.04)
    best, epoch = float('inf'), 0
    inp, val = xt[tr], xt[va]
    for step in range(1, 181):
        net.train()
        train_loss = base.objective(net(inp).squeeze(1).sigmoid(), train)
        opt.zero_grad(set_to_none=True)
        train_loss.backward()
        opt.step()
        if step % 2:
            continue
        net.eval()
        with torch.no_grad():
            loss = float(base.objective(net(val).squeeze(1).sigmoid(), valid))
        if not np.isfinite(loss):
            raise ArithmeticError('Nonfinite validation loss')
        if loss < best - 1.e-5:
            state = {n: v.detach().clone() for n, v in net.state_dict().items()}
            best, epoch = loss, step
        if step - epoch >= 30:
            break
    net.load_state_dict(state)
    with torch.no_grad():
        pred = net(xt[test]).sigmoid().numpy().reshape(-1, 2, 2)
    assert np.array_equal(d['take'][test].reshape(-1, 4), np.tile([a, a, b, b], (len(pred), 1)))
    return d['person'][test][::4], pred[:, 0] - pred[:, 1], epoch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--features', choices=['balanced', 'richer'], default='balanced')
    args = parser.parse_args()
    torch.set_num_threads(2)
    d = base.read(base.CORPUS)
    feats = base.summaries(d)
    if args.features == 'richer':
        feats = richer(d, feats)
    run = base.OUT / 'cross' / args.features
    run.mkdir(exist_ok=True, parents=True)
    tag = base.key([Path(__file__), Path(base.__file__), base.CORPUS,
                    base.BASE / 'train042/app/dataset.py'])
    for a, b in combinations(range(1, 7), 2):
        out = run / f'{a}-{b}.npz'
        if out.exists():
            with np.load(out) as z:
                if str(z['tag']) == tag:
                    continue
        start = time.monotonic()
        estimated = np.full((len(base.SEEDS), 22, 2), np.nan)
        epochs = []
        for j, seed in enumerate(base.SEEDS):
            for k in range(5):
                people, scores, epoch = fit(d, feats, args.features, k, seed, a, b)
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
