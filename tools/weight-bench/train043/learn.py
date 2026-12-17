"""Local 0.4.3 trials on the original 0.4.2 speaker partitions. No audio I/O."""
import argparse
import hashlib
from pathlib import Path
import sys
import time
import os

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE / 'train042/app'))
from dataset import read, split, window_ids  # noqa: E402

CORPUS = BASE / 'obj/kit-build/WeightLab/data/corpus.npz'
OUT = BASE / 'obj/weight043'
EDGES = (.30, .40, .60, .70)
SEEDS = (142, 471, 801, 1183)
TRIALS = ('pooled', 'balanced', 'separate', 'speech', 'cam', 'spectra', 'nopitch', 'linear')


def summaries(d):
    """Fixed summaries per recording. No normalization across speakers here."""
    mel, aux = [], []
    for i in range(len(d['y'])):
        w = window_ids(d, [i])
        x = d['mel'][w][np.arange(96) < d['length'][w, None]].astype('f')
        # Reduce the influence of pauses and isolate voiced spectral shape from level.
        level = x.mean(axis=1)
        x = x[level >= np.quantile(level, .25)]
        x -= x.mean(axis=1, keepdims=True)
        mel.append(np.r_[x.mean(0), x.std(0)])
        aux.append(np.average(d['aux'][w], axis=0, weights=d['length'][w]))
    aux = np.asarray(aux, dtype='f')
    aux[:, 0] = np.log2(aux[:, 0].clip(40))
    return dict(mel=np.array(mel), aux=aux, cam=d['cam'])


def tabular(parts, name):
    a, m, c = parts['aux'], parts['mel'], parts['cam']
    if name == 'cam':
        return c
    if name == 'spectra':
        return m
    if name == 'nopitch':
        a = np.delete(a, [0, 10], axis=1)
    return np.column_stack((a, m, c))


def normalize(x, tr):
    mu = x[tr].mean(0)
    sd = x[tr].std(0).clip(.01)
    return ((x - mu) / sd).clip(-5, 5), (mu, sd)


class Table(nn.Module):
    def __init__(self, width, outputs, linear=False):
        super().__init__()
        self.net = nn.Linear(width, outputs) if linear else nn.Sequential(
            nn.Dropout(.22), nn.Linear(width, 96), nn.LayerNorm(96), nn.SiLU(),
            nn.Dropout(.3), nn.Linear(96, 32), nn.SiLU(), nn.Linear(32, outputs))

    def forward(self, x):
        return self.net(x)


def targets(d, ids, device, pooled=False, fit_weights=None):
    """Both mic paths stay together. The first 132 sources have singer pairs."""
    assert np.array_equal(ids[::2] + 1, ids[1::2])
    assert np.all(d['device'][ids[::2]] == 0) and np.all(d['source'][ids] < 2)
    y = d['y'][ids]
    speech = d['source'][ids] == 1
    zone = np.digitize(y.astype(float).round(6), [.40, .60])
    if fit_weights is None:
        fit_weights = np.ones((2, 3))
        for domain in [0, 1]:
            counts = np.bincount(zone[speech == domain], minlength=3)
            if counts.sum():
                # Square-root inverse frequency. Cap the influence of rare extremes.
                fit_weights[domain] = np.sqrt(counts.sum() / (3 * counts.clip(1))).clip(.6, 2.5)
    w = (1 - .6*d['spread'][ids]) * np.where(d['seconds'][ids] >= 10, 1., .35 if pooled else .75)
    if not pooled:
        w *= fit_weights[speech.astype(int), zone]
        for domain in [True, False]:
            k = speech == domain
            if k.any():
                w[k] /= w[k].sum()
    w /= w.sum()
    i, j = np.triu_indices(len(y), 1)
    use = ((d['person'][ids[i]] == d['person'][ids[j]]) &
           (d['device'][ids[i]] == d['device'][ids[j]]) & ~speech[i])
    i, j = i[use], j[use]
    assert not len(i) or np.all(d['take'][ids[i]] != d['take'][ids[j]])
    gap = y[i] - y[j]
    # Compare a prediction with each ordered boundary. Keep some uncertainty
    # near a boundary without treating a noisy label as a middle observation.
    temp = .012 + .08*d['spread'][ids]
    soft = 1 / (1 + np.exp((np.array(EDGES) - y[:, None]) / temp[:, None]))
    f = lambda x: torch.as_tensor(x, device=device, dtype=torch.float32)
    idx = lambda x: torch.as_tensor(x, device=device, dtype=torch.long)
    return (f(y), f(w), f(soft), idx(i), idx(j), f(gap), idx(speech), f(EDGES)), fit_weights


def objective(pred, data):
    y, weights, soft, i, j, gap, _, edges = data
    residual = F.smooth_l1_loss(pred, y, reduction='none', beta=.08)
    ordinal = F.binary_cross_entropy_with_logits(
        (pred[:, None] - edges) / .064, soft, reduction='none').mean(1)
    # The second path is simulated from the first. Compare scores before rounding.
    mic = (pred[::2] - pred[1::2]).square().mean()
    loss = ((ordinal + 4*residual)*weights).sum() + 8*mic
    if len(i):
        diff = pred[i] - pred[j]
        change = F.smooth_l1_loss(diff, gap, beta=.08)
        ranking = F.softplus(-12 * diff * gap.sign()) * (gap.abs() / .11).clamp(max=1)
        loss = loss + 1.5*change + .25*ranking.mean()
    return loss


def select(logits, data):
    return logits.gather(1, data[6][:, None]).squeeze(1).sigmoid()


def partitions(d, k, speech_only=False, rotate=1):
    if rotate == 1:
        tr, va, test, tt = split(d, k)
    else:
        f = d['fold']
        v = (k + rotate) % 5
        assert v != k
        tr, va = np.where((f >= 0) & (f != v) & (f != k))[0], np.where(f == v)[0]
        test, tt = np.where(f == k)[0], np.where(f == -1)[0]
    if speech_only:
        tr, va = (ix[d['source'][ix] == 1] for ix in (tr, va))
    sets = [set(d['person'][ix]) for ix in (tr, va, test, tt)]
    assert sum(map(len, sets)) == len(set.union(*sets))
    return tr, va, np.r_[test, tt]


def fit_table(d, features, method, k, seed, device, rotate):
    tr, va, test = partitions(d, k, method == 'speech', rotate)
    x, norm = normalize(tabular(features, method), tr)
    xt = torch.as_tensor(x, device=device, dtype=torch.float32)
    train, weights = targets(d, tr, device, method == 'pooled')
    valid, _ = targets(d, va, device, fit_weights=weights)
    torch.manual_seed(seed + 1009*k)
    two = method not in ('pooled', 'balanced', 'speech')
    model = Table(x.shape[1], 2 if two else 1, method == 'linear').to(device)
    def predict(inp):
        logits = model(inp)
        return logits if two else logits.expand(-1, 2)

    opt = torch.optim.AdamW(model.parameters(), lr=.0025, weight_decay=.04)
    fit_x, val_x = xt[tr], xt[va]
    best, epoch = float('inf'), 0
    for step in range(1, 181):
        model.train()
        train_loss = objective(select(predict(fit_x), train), train)
        opt.zero_grad(set_to_none=True)
        train_loss.backward()
        opt.step()
        if step % 2:
            continue
        model.eval()
        with torch.no_grad():
            loss = float(objective(select(predict(val_x), valid), valid))
        if not np.isfinite(loss):
            raise ArithmeticError('Nonfinite validation loss')
        if loss < best - 1.e-5:
            state = {n: v.detach().clone() for n, v in model.state_dict().items()}
            best, epoch = loss, step
        if step - epoch >= 30:
            break
    model.load_state_dict(state)
    with torch.no_grad():
        pred = predict(xt[test]).sigmoid().cpu().numpy()
    return test, pred, state, norm, epoch, best


def key(sources):
    h = hashlib.sha256()
    for path in sources:
        h.update(path.read_bytes())
    return h.hexdigest()[:14]


def save_run(folder, test, pred, state, norm, epoch, best, elapsed):
    assert pred.shape == (len(test), 2) and np.isfinite(pred).all()
    folder.mkdir(parents=True, exist_ok=True)
    state = {n: v.detach().cpu() for n, v in state.items()}
    torch.save(state, folder / 'model.pt')
    with (folder / 'out.tmp').open('wb') as f:
        np.savez(f, ids=test, pred=pred, epoch=epoch, loss=best, seconds=elapsed,
                 parameters=sum(v.numel() for v in state.values()), mu=norm[0], sd=norm[1])
    os.replace(folder / 'out.tmp', folder / 'out.npz')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--trials', nargs='+', choices=TRIALS, default=TRIALS)
    parser.add_argument('--seeds', type=int, default=4, choices=range(1, 5))
    parser.add_argument('--rotate', type=int, default=1, choices=range(1, 5))
    args = parser.parse_args()
    torch.set_num_threads(3)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    run = OUT / key([Path(__file__), CORPUS, BASE / 'train042/app/dataset.py'])
    print('Local recording models', device, run)
    d = read(CORPUS)
    feats = summaries(d)
    for method in args.trials:
        for seed in SEEDS[:args.seeds]:
            for k in range(5):
                folder = run / method / f'r{args.rotate}-{seed}-{k}'
                if (folder / 'out.npz').exists():
                    continue
                start = time.monotonic()
                result = fit_table(d, feats, method, k, seed, device, args.rotate)
                elapsed = time.monotonic() - start
                save_run(folder, *result, elapsed)
                print(method, seed, k, 'epoch', result[-2], 'loss %.4f  %.2fs' % (result[-1], elapsed))


if __name__ == '__main__':
    main()
