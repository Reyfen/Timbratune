"""Audit held-out coverage, repeatability, paired errors and uncertainty of averages."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from probes import stable_labels


def jobs(run, rotations, methods):
    fits, seconds = 0, 0.
    d = ev.corpus()
    folders = [p for p in (ev.ROOT / run).iterdir() if p.is_dir()]
    assert len(folders) == methods
    for folder in folders:
        for i in range(rotations):
            predictions, meta = ev.collect(folder, d, i+1)
            assert predictions.shape == (4, 556, 2) and len(meta)==20
            assert np.isfinite(predictions).all() and (predictions >= 0).all() and (predictions <= 1).all()
            assert all(v['epoch'] > 0 and v['seconds'] > 0 for v in meta)
            seconds += sum(m['seconds'] for m in meta)
            fits += len(meta)
    return dict(run=run, fits=fits, seconds=seconds)


def speech():
    d = ev.corpus()
    stable, votes = stable_labels()
    assert np.allclose(votes.mean(1), d['y'][264:524:2])
    y = np.digitize(votes.mean(1), [.4,.6])
    assert np.bincount(y).tolist() == [18,74,38]
    assert np.bincount(y[stable]).tolist() == [13,29,32]
    long = d['seconds'][264:524:2]>=10
    assert long.sum()==16
    with np.load(ev.ROOT / 'low-10/scores.npz') as data:
        raw = data['acoustic-0'][:260].reshape(-1, 2)
        assert np.isfinite(raw).all()
    with np.load(ev.ROOT / 'readout-10/scores.npz') as other:
        assert np.allclose(raw.ravel(), other['acoustic-0-1'][:260, 0], atol=1e-6)
    with np.load(ev.ROOT / 'decisions-4/predictions.npz') as data:
        second = np.clip(data['branches-0'][1, 264:524].reshape(-1,2)-1, 0, 2)
    first = np.digitize(raw, [.4,.6])
    info = pd.read_csv(ev.BASE / 'obj/vi.tsv', sep='\t')
    k = info.wav_path.map(lambda p: Path(p).stem)
    noisy = pd.read_csv(ev.BASE / 'obj/noisy_vi.csv').set_index('rec_id').loc[k]
    old = np.column_stack([d['v032'][264:524:2], noisy.legacy])
    release = np.digitize(old, [10,12.5])
    release[(old < 0) | (old >= 20)] = -1
    student = next(band for key, _, band in ev.baseline(d) if key == '042-student')
    student = np.clip(student[264:524].reshape(-1,2)-1, 0, 2)
    rng = np.random.default_rng(4307)
    resample = rng.integers(0, len(y), size=(10000,len(y)))
    rows = []
    for path in range(2):
        hit = first[:, path] == y
        old_hit = release[:, path] == y
        prior_hit = student[:, path] == y
        agreement = first[:, path] == second[:, path]
        for label, valid in [('all', np.ones(len(y),bool)), ('long',long), ('light',y==0),
                             ('clear',stable), ('agree',agreement), ('split',~agreement),
                             ('agree_light',agreement & (first[:, path]==0))]:
            rows.append(dict(input=path, subset=label, n=valid.sum(), right=hit[valid].sum(),
                             opposite=(abs(first[:, path]-y)[valid]==2).sum(),
                             release=old_hit[valid].sum(), student=prior_hit[valid].sum(),
                             light=(hit & valid & (y==0)).sum(),
                             false_light=((first[:, path]==0) & valid & (y!=0)).sum()))
        for label, ref in [('032', old_hit), ('042', prior_hit)]:
            delta = hit.astype(float)-ref
            low, high = np.percentile(delta[resample].mean(1)*100, [2.5,97.5])
            print('Speech', path, 'over', label, 'pp %.1f (%.1f, %.1f)' % (100*delta.mean(), low, high))
    pd.DataFrame(rows).to_csv(ev.ROOT / 'low-10/coverage.csv', index=False)
    print(pd.DataFrame(rows).to_string(index=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', nargs=4, help='table, sequence, intervention and full run IDs')
    args = parser.parse_args()
    times = [jobs(run, rotations, count)
             for run, rotations, count in zip(args.runs, [1,1,4,4], [8,6,8,7])]
    for name in ('balanced','richer','recheck','full-conv','full-branches',
                 'dual-richer','dual-branches','thin-richer'):
        total = 0.
        fits = 0
        for a in range(1,7):
            for b in range(a+1, 7):
                with np.load(ev.ROOT / 'cross' / name / f'{a}-{b}.npz') as raw:
                    total += float(raw['seconds'])
                    fits += len(raw['epochs'])
                    assert raw['scores'].shape == (4,22,2) and np.isfinite(raw['scores']).all()
        assert fits == 300
        times.append(dict(run=name, fits=fits, seconds=total))
    sizes = pd.DataFrame(times)
    print('Fits', sizes.fits.sum(), 'summed job seconds', sizes.seconds.sum())
    sizes.to_csv(ev.ROOT / 'timings.csv', index=False)
    speech()


if __name__ == '__main__':
    main()
