"""Direct comparisons to training-fold speech references, without fixed voice targets."""
from pathlib import Path
import sys
import time
import os

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn as base
import full

# Blocks, weight of same-singer comparisons, and F0 consistency.
TRIALS = {'speech': ('all', 0., 0.), 'guided': ('all', .4, 15.),
          'engine': ('engine', .4, 15.), 'front': ('conv', .4, 15.),
          'early': ('early', .4, 15.), 'shared': ('all', .4, 0.)}


class Comparator(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.net = nn.Sequential(nn.Dropout(.25), nn.Linear(width, 96), nn.LayerNorm(96),
                                 nn.SiLU(), nn.Dropout(.25), nn.Linear(96, 17))

    def embed(self, x):
        out = self.net(x)
        return out[..., :1], out[..., 1:9].tanh(), out[..., 9:].tanh()

    @staticmethod
    def compare(first, second):
        # Skew interaction. Swapping the two inputs exactly negates the gap.
        t, a, b = first
        u, c, e = second
        return .25*(t - u.T) + .05*(a @ e.T - b @ c.T)

    def forward(self, x):
        h = self.embed(x)
        return self.compare(h, h)


def pairs(d, ix, device, same_weight):
    y = d['y'][ix]
    song = d['source'][ix] == 0
    speech = ~song
    same = d['person'][ix, None] == d['person'][ix]
    path = d['device'][ix, None] == d['device'][ix]
    gap = y[:, None]-y
    w = np.where(d['seconds'][ix] >= 10, 1., .8) * (1.-.6*d['spread'][ix])
    w *= np.where(y < .4, 1.8, np.where(y > .6, 1.25, 1.))
    base_w = w[:, None]*w*abs(gap).clip(.03, .17)
    # A speech comparison must join two different speakers. A song comparison
    # must join two performances of the same singer on the same path.
    s = base_w * (speech[:, None] & speech & ~same)
    m = base_w * (song[:, None] & song & same & path)
    weights = s / s.sum() + same_weight*m / max(m.sum(), 1.e-6)
    sigma = .04+.12*(d['spread'][ix, None]+d['spread'][ix])
    return tuple(torch.as_tensor(z, dtype=torch.float32, device=device)
                 for z in (gap, weights, 1./(1.+np.exp(-gap/sigma))))


def loss(estimate, info):
    delta, weight, target = info
    ordinal = F.binary_cross_entropy_with_logits(estimate/.07, target, reduction='none')
    error = F.smooth_l1_loss(estimate, delta, beta=.10, reduction='none')
    return ((ordinal + 3*error)*weight).sum()


def view(x, mode):
    if mode == 'engine':
        return x[..., :374]
    if mode == 'early':
        return x[..., :-1536]
    if mode == 'conv':
        return np.concatenate([x[..., :374], x[..., -1536:]], axis=-1)
    return x


def prepare(source, name, fold, rotate, device):
    d, x, f0, ids, stress = source
    mode, shared, strength = TRIALS[name]
    tr, va, test = base.partitions(d, fold, shared == 0., rotate)
    ref = tr[d['source'][tr]==1][::2]
    assert len(ref)==78 and np.all(d['device'][ref]==0)
    assert not set(d['person'][ref]) & set(d['person'][test])
    norm, (mu, sd) = base.normalize(view(x, mode), tr)
    use = np.isin(ids+100, d['person'][tr])
    as_float = lambda z: torch.as_tensor(z, dtype=torch.float32, device=device)
    apply = lambda z: as_float(((view(z, mode)-mu)/sd).clip(-5.,5.))
    return (as_float(norm[tr]), as_float(norm[va]), as_float(norm[test]), apply(f0[use]), apply(stress),
            pairs(d, tr, device, shared), pairs(d, va, device, shared), test, (mu, sd),
            as_float(norm[ref]), as_float(d['y'][ref]), strength)


def fit(data, seed, fold, device):
    tx, vx, hx, shift, stress, train, valid, test, norm, ref, y, strength = data
    torch.manual_seed(seed + 1009*fold)
    net = Comparator(tx.shape[1]).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=.0012, weight_decay=.04)
    best, epoch = float('inf'), 0
    for step in range(1, 161):
        net.train()
        estimate = net(tx)
        value = loss(estimate, train) + 5*(estimate[::2]-estimate[1::2]).square().mean()
        if strength:
            net.eval()
            tracks = net.embed(shift.flatten(0, 1))
            shifts = net.compare(tracks, net.embed(ref)).view(len(shift), 3, -1)
            value = value + strength*(shifts[:, 1:] - shifts[:, :1]).square().mean()
        opt.zero_grad(set_to_none=True)
        value.backward()
        torch.nn.utils.clip_grad_norm_(net.parameters(), 2.)
        opt.step()
        if step % 2:
            continue
        net.eval()
        with torch.no_grad():
            validation = float(loss(net(vx), valid))
        if not np.isfinite(validation):
            raise ArithmeticError('Nonfinite validation loss')
        if validation < best-1.e-5:
            state = {n: v.detach().clone() for n, v in net.state_dict().items()}
            best, epoch = validation, step
        if step-epoch >= 24:
            break
    net.load_state_dict(state)
    with torch.no_grad():
        gap = net.compare(net.embed(torch.cat([hx, stress])), net.embed(ref))
        # Median rating inferred from the 78 references vs interpolated rank.
        # Neither rule uses ratings or frequency counts from the test set.
        numeric = torch.quantile(y[None] + gap, .5, dim=1).clamp(0,1)
        rank = torch.sigmoid(gap/.03).mean(1)
        quantile = torch.quantile(y, rank)
        values = torch.stack([numeric, quantile], dim=1).cpu().numpy()
    return (test, values[:len(test)], state, norm, epoch, best), values[len(test):]


def main():
    torch.set_num_threads(2)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.2)
    tag = base.key([Path(__file__), Path(full.__file__), Path(base.__file__), base.CORPUS])
    run = base.OUT / tag
    print('Reference comparisons', device, run)
    source = full.prepare()
    for rotate in range(1, 5):
        for method in TRIALS:
            start = time.monotonic()
            for k in range(5):
                data = prepare(source, method, k, rotate, device)
                for seed in base.SEEDS:
                    folder = run / method / f'r{rotate}-{seed}-{k}'
                    if (folder / 'out.npz').exists() and (folder / 'stress.npz').exists():
                        continue
                    begin = time.monotonic()
                    result, stress = fit(data, seed, k, device)
                    base.save_run(folder, *result, time.monotonic()-begin)
                    np.savez(folder / 'stress.npz', prediction=stress)
            print(method, rotate, '%.1fs' % (time.monotonic()-start))


if __name__ == '__main__':
    main()
