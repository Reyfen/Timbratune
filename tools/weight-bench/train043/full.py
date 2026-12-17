"""Train full-recording heads on frozen 94M WavLM features, with optional F0 controls."""
from pathlib import Path
import sys
import argparse
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn as base
from robust import inputs

# architecture, F0 consistency, extra inverse-frequency ordinal loss
METHODS = {'richer': ('early', 0., 0.), 'steady': ('early', 30., 0.),
           'sensitive': ('early', 20., .6), 'conv': ('conv', 20., .6),
           'branches': ('multi', 0., .6), 'invariant': ('multi', 30., .6),
           'ordinal': ('multi', 10., 2.)}


def stack(folder, n):
    def pool(i):
        h = np.load(base.OUT / folder / f'{i:03d}.npy').astype('f')
        return np.r_[h[:, 1:4].mean(1).mean(0), h[:, 0].mean(0)]
    return np.stack([pool(i) for i in range(n)])


def prepare():
    d, x, f0, ids, stress = inputs()
    assert np.array_equal(ids, np.arange(130))
    x = np.column_stack([x, stack('features', len(x))])
    f0 = np.concatenate([f0, stack('shift-features', len(f0)*3).reshape(len(f0), 3, -1)], axis=2)
    stress = np.column_stack([stress, stack('control-features', len(stress))])
    return d, x, f0, ids, stress


class Branches(nn.Module):
    """Separate capacities for the 0.4.0, Mel, CAM++ and two WavLM inputs."""
    widths = (22, 160, 192, 1536, 1536)

    def __init__(self):
        super().__init__()
        self.branches = nn.ModuleList(nn.Sequential(
            nn.Dropout(.15), nn.Linear(n, 32), nn.LayerNorm(32), nn.SiLU()) for n in self.widths)
        self.head = nn.Sequential(nn.Dropout(.3), nn.Linear(160, 32), nn.SiLU(), nn.Linear(32, 1))

    def forward(self, x):
        parts = x.split(self.widths, dim=-1)
        return self.head(torch.cat([layer(p) for p, layer in zip(parts, self.branches)], -1))


def ordinal(score, y, w):
    # Reweight the positive and negative sides of each main boundary independently.
    pos = torch.stack([y < .4, y >= .6], dim=1).float()
    count = pos.mean(0).clamp(.05, .95)
    factor = .5 * (pos/count + (1-pos)/(1-count))
    logits = torch.stack([.4-score, score-.6], dim=1) / .05
    error = F.binary_cross_entropy_with_logits(logits, pos, reduction='none')
    return (error * factor * w[:, None]).mean(1).sum() / w.sum()


def arrays(d, x, f0, ids, stress, k, rotate, kind, device):
    tr, va, test = base.partitions(d, k, rotate=rotate)
    def part(a):
        if kind == 'early':
            return a[..., :-1536]
        if kind == 'conv':
            return np.concatenate([a[..., :374], a[..., -1536:]], axis=-1)
        return a
    z, (mu, sd) = base.normalize(part(x), tr)
    use = np.isin(ids + 100, d['person'][tr])
    assert not np.isin(ids[use]+100, d['person'][np.r_[va, test]]).any()
    to = lambda b: torch.as_tensor(b, device=device, dtype=torch.float32)
    scaled = lambda b: to(((part(b)-mu)/sd).clip(-5, 5))
    train, weights = base.targets(d, tr, device)
    valid, _ = base.targets(d, va, device, fit_weights=weights)
    return (to(z[tr]), to(z[va]), to(z[test]), scaled(f0[use]), scaled(stress),
            train, valid, va, test, (mu, sd), np.where(d['source'][tr] == 1)[0])


def fit(prepared, method, k, seed, device):
    tx, vx, hx, shift, stress, train, valid, va, test, norm, speech = prepared
    kind, penalty, extra = METHODS[method]
    torch.manual_seed(seed + 1009*k)
    net = (Branches() if kind == 'multi' else base.Table(tx.shape[1], 1)).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=.0025, weight_decay=.04)
    best, epoch = float('inf'), 0
    speech = torch.as_tensor(speech, device=device)
    y, weights = train[0][speech], train[1][speech]
    for step in range(1, 181):
        net.train()
        score = net(tx)[:, 0].sigmoid()
        loss = base.objective(score, train)
        if extra:
            loss = loss + extra*ordinal(score[speech], y, weights)
        if penalty:
            net.eval()
            v = net(shift).squeeze(-1).sigmoid()
            loss = loss + penalty * (v[:, 1:]-v[:, :1]).square().mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        if step % 2:
            continue
        net.eval()
        with torch.no_grad():
            validation = float(base.objective(net(vx)[:, 0].sigmoid(), valid))
        if not np.isfinite(validation):
            raise ArithmeticError('Nonfinite validation loss')
        if validation < best - 1.e-5:
            state = {n: v.detach().clone() for n, v in net.state_dict().items()}
            best, epoch = validation, step
        if step - epoch >= 30:
            break
    net.load_state_dict(state)
    with torch.no_grad():
        score = lambda a: net(a).sigmoid().cpu().numpy()[:, 0]
        pred, checks, validation = score(hx), score(stress), score(vx)
    return (test, np.repeat(pred[:, None], 2, axis=1), state, norm, epoch, best), checks, va, validation


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--trials', nargs='+', choices=METHODS, default=list(METHODS))
    parser.add_argument('--rotate', nargs='+', type=int, default=[1], choices=range(1, 5))
    parser.add_argument('--cpu', action='store_true')
    args = parser.parse_args()
    torch.set_num_threads(2)
    device = 'cuda' if torch.cuda.is_available() and not args.cpu else 'cpu'
    if device == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.16)
    run = base.OUT / base.key([Path(__file__), Path(base.__file__), base.CORPUS, base.HERE / 'robust.py',
                              base.HERE / 'intervene.py', base.HERE / 'check_controls.py',
                              base.HERE / 'controls.py', base.BASE / 'train042/app/dataset.py',
                              base.HERE / 'represent.py', base.HERE / 'transfer_shift.py',
                              base.HERE / 'transfer_controls.py'])
    print('Local frozen-feature trials', device, run)
    data = prepare()
    for r in args.rotate:
        for method in args.trials:
            start = time.monotonic()
            for k in range(5):
                batch = arrays(*data, k, r, METHODS[method][0], device)
                for seed in base.SEEDS:
                    folder = run / method / f'r{r}-{seed}-{k}'
                    if (folder / 'out.npz').exists() and (folder / 'stress.npz').exists():
                        continue
                    begin = time.monotonic()
                    result, pred, va, valid = fit(batch, method, k, seed, device)
                    base.save_run(folder, *result, time.monotonic()-begin)
                    np.savez(folder / 'stress.npz', prediction=pred, val_ids=va, validation=valid)
            print(method, r, '%.1fs' % (time.monotonic()-start))


if __name__ == '__main__':
    main()
