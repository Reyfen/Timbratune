"""Within-take decisions for local research only. No human labels for these clips."""
from pathlib import Path
import sys
import argparse
import csv

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn
from full import METHODS, Branches

DEST = learn.OUT / 'sections'


def data():
    x = []
    for i in range(8):
        for j in range(4):
            for w in range(4):
                with np.load(DEST / f'{i}_{j}_{w}.npz') as raw:
                    x.append({k: raw[k] for k in raw.files})
    n = len(x)
    counts = np.array([len(f['aux']) for f in x])
    mel = np.vstack([v['mel'] for v in x]).reshape(-1, 96, 80)
    src = dict(cam=np.stack([f['cam'] for f in x]), mel=mel, y=np.full(n, -1.),
               aux=np.vstack([f['aux'] for f in x]), length=np.full(len(mel), 96),
               first=np.cumsum(counts)-counts, count=counts)
    base = learn.tabular(learn.summaries(src), 'balanced')
    h = [f['representation'].astype('f') for f in x]
    side = [np.r_[a[:, 1:4].mean(1).mean(0), a[:, 0].mean(0)] for a in h]
    scores = np.column_stack([base, side])
    assert scores.shape == (128, 3446)
    return scores, np.array([f['v032'] for f in x]), np.array([f['legacy'] for f in x])


@torch.no_grad()
def predict(folder, x, rotations):
    kind = METHODS[folder.name][0]
    if kind == 'early':
        x = x[:, :-1536]
    if kind == 'conv':
        x = np.column_stack([x[:, :374], x[:, -1536:]])
    model = (Branches() if kind == 'multi' else learn.Table(x.shape[1], 1)).eval()
    outputs = []
    for r in range(1, rotations+1):
        for seed in learn.SEEDS:
            for fold in range(5):
                p = folder / f'r{r}-{seed}-{fold}'
                model.load_state_dict(torch.load(p / 'model.pt', map_location='cpu', weights_only=True))
                with np.load(p / 'out.npz') as data:
                    z = ((x-data['mu']) / data['sd']).clip(-5, 5)
                    assert np.array_equal(data['ids'][-32:], np.arange(524, 556))
                    reference = data['pred'][-32:, 0]
                values = model(torch.tensor(z, dtype=torch.float32))[:, 0].sigmoid().numpy()
                outputs.append(np.column_stack([values.reshape(32, 4), reference]))
    return np.mean(outputs, axis=0).reshape(8, 4, 5)


def measures(name, scores, old):
    bands = np.digitize(scores, [10, 12.5] if old else [.4, .6])
    valid = (scores >= 0) & (scores < 20) if old else np.ones_like(scores, dtype=bool)
    for label, ix in [('12s', [0, 1, 2]), ('24s', [3]), ('whole', [4])]:
        z = scores[:, :, ix]
        codes = bands[:, :, ix]
        intended = (z[4:6, None] > z[None, :4]).sum()
        # One microphone throughout a comparison. Agreement with the full
        # recording is a repeatability check, not an external accuracy target.
        equal = (codes == bands[:, :, 4:]) & valid[:, :, ix] & valid[:, :, 4:]
        yield dict(model=name, seconds=label, observations=z.size, agreement=int(equal.sum()),
                   mic_unanimous=int(((codes == codes[:, :1]).all(1) & valid[:, :, ix].all(1)).sum()),
                   mic_sets=8*len(ix), intended=int(intended), pairs=32*len(ix),
                   preferred_light=int(((codes[:2] == 0) & valid[:2, :, ix]).sum()),
                   heavy=int(((codes[4:6] == 2) & valid[4:6, :, ix]).sum()),
                   median_shift=float(np.median(abs(z - scores[:, :, 4:]))))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--rotations', type=int, default=4)
    args = parser.parse_args()
    torch.set_num_threads(2)
    x, ref, dev = data()
    d = learn.read(learn.CORPUS)
    sources = {}
    for key, old in [('032', ref), ('040', dev)]:
        sources[key] = np.column_stack([old.reshape(32, 4), d['v'+key][-32:]]).reshape(8, 4, 5)
    for name in METHODS:
        sources[name] = predict(learn.OUT / args.run / name, x, args.rotations)
    rows = [r for k, v in sources.items() for r in measures(k, v, k in ('032','040'))]
    with (DEST / f'results-{args.rotations}.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    np.savez(DEST / f'scores-{args.rotations}.npz', **sources)
    print('Saved section scores', len(rows))


if __name__ == '__main__':
    main()
