"""Evaluate the stored folds with normal bench Python, never deserialize models."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from accuracy import design  # noqa: E402

ROOT = BASE / 'obj/weight043'
KIT = BASE / 'obj/kit-build/WeightLab'
EDGES = [.30, .40, .60, .70]
NAMES = ['very light', 'light', 'middle', 'heavy', 'very heavy']


def corpus():
    with np.load(KIT / 'data/corpus.npz', allow_pickle=False) as ds:
        return {k: ds[k] for k in ('y', 'device', 'source', 'fold', 'take', 'person', 'seconds', 'spread',
                                   'v032', 'v040')}


def collect(folder, d, rotate=1):
    """Only average complete sets of five folds, with identical coverage."""
    seeds = sorted({int(p.parent.name.split('-')[1]) for p in folder.glob(f'r{rotate}-*-*/out.npz')})
    scores, meta = [], []
    for seed in seeds:
        paths = [folder / f'r{rotate}-{seed}-{i}/out.npz' for i in range(5)]
        if not all(p.is_file() for p in paths):
            continue
        total = np.zeros((len(d['y']), 2))
        n = np.zeros(len(total))
        for i, p in enumerate(paths):
            with np.load(p, allow_pickle=False) as a:
                ids = a['ids']
                assert np.array_equal(ids, np.where((d['fold'] == i) | (d['fold'] < 0))[0])
                assert a['pred'].shape == (len(ids), 2)
                total[ids] += a['pred']
                n[ids] += 1
                meta.append(dict(model=folder.name, seed=seed, fold=i, rotation=rotate,
                                 **{k: a[k].item() for k in ['loss', 'epoch', 'parameters', 'seconds']}))
        assert np.all(n[d['source'] < 2] == 1) and np.all(n[d['source'] == 2] == 5)
        scores.append(total / n[:, None])
    if not scores:
        return None, []
    return np.array(scores), meta


def baseline(d):
    previous = KIT / 'results/b665b1c53dcb42f4/merged/predictions.csv'
    if previous.is_file():
        for name, g in pd.read_csv(previous).groupby('method'):
            x = g.sort_values('index')
            assert np.array_equal(x['index'].values, np.arange(len(d['y'])))
            scores = x.score.to_numpy()
            yield '042-' + name, scores, x.prediction.map(NAMES.index).values
            if name == 'student':
                yield '042-score', scores, np.digitize(scores, EDGES)


def compare(d, pairs, name, score, label, old=False):
    a = (pairs.person * 6 + pairs.song1 - 1).to_numpy() * 2
    b = (pairs.person * 6 + pairs.song2 - 1).to_numpy() * 2
    gap = pairs.gap.to_numpy()
    assert np.allclose((d['y'][a] - d['y'][b])*9, gap, atol=1e-5)
    large = np.abs(gap) >= 1
    conflict = large & (gap * pairs.st.to_numpy() > 0)
    assert large.sum() == 76 and conflict.sum() == 34
    rows = []
    actual = np.digitize(d['y'].astype(float).round(6), EDGES)
    broad = lambda y: np.clip(y-1, 0, 2)
    for mic in range(2):
        if mic == 1 and name == '032':
            continue
        change = score[a+mic] - score[b+mic]
        hit = change*gap > 0
        for domain, mask in [('speech', d['source'] == 1),
                             ('long', (d['source'] == 1) & (d['seconds'] >= 10)),
                             ('songs', d['source'] == 0)]:
            use = mask & (d['device'] == mic)
            y = actual[use]
            zone = label[use]
            ok = (score[use] >= 0) & (score[use] < 20) if old else np.ones(len(y), bool)
            x, z = broad(y), broad(zone)
            correct = (x == z) & ok
            recalls = [correct[x == h].mean() for h in range(3)]
            mae = np.abs(score[use] - d['y'][use]).mean() * (9 if domain == 'songs' else 6)
            rec = dict(model=name, mic=mic, group=domain, n=len(y), right=correct.sum(),
                       balanced=100*np.mean(recalls), light=correct[x == 0].sum(),
                       middle=correct[x == 1].sum(), heavy=correct[x == 2].sum(),
                       false_light=((z == 0) & (x != 0) & ok).sum(),
                       reverse=((np.abs(z - x) == 2) & ok).sum(), invalid=(~ok).sum())
            if not old:
                rec.update(exact=(zone == y).sum(), serious=(abs(zone-y) >= 2).sum(), mae=mae,
                           mic_flip=(broad(label[mask & (d['device'] == 0)]) !=
                                     broad(label[mask & (d['device'] == 1)])).sum(),
                           very_light=((zone == 0) & (y == 0)).sum(),
                           false_very_light=((zone == 0) & (y != 0)).sum())
            if domain == 'songs':
                rec.update(order=hit.sum(), large_wrong=(~hit & large).sum(),
                           conflict=hit[conflict].sum(), similar=hit[np.abs(pairs.st) <= 1].sum())
                if not old:
                    rec.update(gap_mae=np.mean(np.abs(9*change-gap)))
            rows.append(rec)
    return rows


def devices(d, name, score, label):
    tt = d['source'] == 2
    values = score[tt].reshape(8, 4)
    codes = label[tt].reshape(8, 4)
    i, j = np.triu_indices(8, 1)
    delta = np.sign(values[i] - values[j])
    cross = values[4:6, None, :, None] - values[None, :4, None, :]
    opposite = (cross[:, :, ~np.eye(4, dtype=bool)] <= 0).sum()
    return dict(model=name, same_mic=(values[4:6, None, :] > values[None, :4]).sum(),
                agree=((delta == delta[:, :1]).all(1) & (delta[:, 0] != 0)).sum(),
                switches_wrong=opposite, preferred_light=(codes[:2] < 2).sum(),
                heavy=(codes[4:6] > 2).sum(), extreme_light=(codes[2] == 0).sum(),
                avg_range=np.ptp(values, axis=1).mean())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', nargs='+')
    parser.add_argument('--rotate', type=int, default=1)
    parser.add_argument('--report', default='audit')
    args = parser.parse_args()
    d = corpus()
    pairs = design()
    rows, mics, fits, scores = [], [], [], {}
    def add(name, score, label, old=False):
        rows.extend(compare(d, pairs, name, score, label, old))
        mics.append(devices(d, name, score, label))
        scores[name] = score

    for name in ['032', '040']:
        raw = d['v' + name]
        add(name, raw, np.digitize(raw, [10, 12.5]) + 1, True)
    for trial in baseline(d):
        add(*trial)
    for run in args.runs:
        for folder in sorted((ROOT / run).iterdir()):
            if not folder.is_dir():
                continue
            data, meta = collect(folder, d, args.rotate)
            if data is None:
                continue
            fits.extend(meta)
            avg = data.mean(0)
            for column, suffix in [(1, ''), (0, '-song')]:
                if not column and np.array_equal(avg[:, 0], avg[:, 1]):
                    continue
                name = folder.name + suffix
                if name in scores:
                    raise ValueError(f'Duplicate {name}')
                values = avg[:, column]
                add(name, values, np.digitize(values, EDGES))
    out = ROOT / args.report
    out.mkdir(exist_ok=True, parents=True)
    table = pd.DataFrame(rows)
    table.to_csv(out / 'metrics.csv', index=False, float_format='%.6f')
    pd.DataFrame(mics).to_csv(out / 'devices.csv', index=False, float_format='%.6f')
    pd.DataFrame(fits).to_csv(out / 'jobs.csv', index=False)
    np.savez(out / 'scores.npz', **scores)
    print(out)
    print(table[(table.group == 'speech') & (table.mic == 0) & ~table.model.str.endswith('-song')]
          .drop(columns=['mic', 'group', 'n', 'order', 'large_wrong', 'conflict', 'similar', 'gap_mae'])
          .round(2).to_string(index=False))


if __name__ == '__main__':
    main()
