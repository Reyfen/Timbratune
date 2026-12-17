"""Training-only calibration of broad ranges for speech. Never use the outer fold."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from probes import metrics, stable_labels
from iterations import changes


def cutpoints(score, y, duration, power):
    # Provisional truth stays fixed. Only move the decision boundaries, within
    # a limited interval and with a penalty for changing them on small samples.
    if power == 0:
        return np.array([.40, .60])
    a, b = np.meshgrid(np.arange(.37, .501, .01), np.arange(.52, .641, .01))
    a, b = a.ravel(), b.ravel()
    mask = b - a >= .08 - 1.e-6
    edges = np.column_stack([a[mask], b[mask]])
    actual = np.digitize(y, [.4, .6])
    count = np.bincount(actual, minlength=3)
    pred = (score[None, :, None] >= edges[:, None, :]).sum(2)
    weights = (len(score)/(3*count[actual]))**power
    weights *= np.where(duration >= 10, 1., .8)
    penalty = (pred-actual)**2 @ weights / weights.sum()
    penalty += .10*np.mean(pred[:, ::2] != pred[:, 1::2], axis=1)
    penalty += 3*np.square(edges - [.40, .60]).sum(1)
    return edges[np.argmin(penalty)]


def collect(folder, d, rotations):
    n = len(d['y'])
    predicted = np.zeros((5, n))
    observed = np.zeros((5, n), dtype=int)
    check = np.zeros((5, 370))
    for k in range(5):
        for r in range(1, rotations+1):
            val_fold = (k+r) % 5
            for seed in [142, 471, 801, 1183]:
                p = folder / f'r{r}-{seed}-{k}'
                with np.load(p / 'out.npz') as f, np.load(p / 'stress.npz') as g:
                    test = f['ids']
                    val = g['val_ids']
                    assert np.array_equal(test, np.where((d['fold']==k) | (d['fold']==-1))[0])
                    assert np.array_equal(val, np.where(d['fold']==val_fold)[0])
                    assert not set(d['person'][test]) & set(d['person'][val])
                    predicted[k, test] += f['pred'][:, 1]
                    predicted[k, val] += g['validation']
                    observed[k, np.r_[test, val]] += 1
                    check[k] += g['prediction']
    return predicted / observed.clip(1), observed, check/(4*rotations)


def rules(folder, d, rotations):
    pred, count, controls = collect(folder, d, rotations)
    for power in [0., .5, 1.]:
        score = np.zeros(len(d['y']))
        bands = np.zeros(len(score), dtype=int)
        boundaries = []
        for k in range(5):
            test = d['fold']==k
            fit = (d['source']==1) & ~test & (count[k] > 0)
            assert np.all(count[k, test] == rotations*4)
            assert np.all(count[k, fit] == 4)
            assert not set(d['person'][fit]) & set(d['person'][test])
            limits = cutpoints(pred[k, fit], d['y'][fit], d['seconds'][fit], power)
            score[test] = pred[k, test]
            bands[test] = np.digitize(score[test], [.30, *limits, .70])
            boundaries.append(limits)
        tt = d['source']==2
        score[tt] = pred[:, tt].mean(0)
        edges = np.median(boundaries, 0)
        bands[tt] = np.digitize(score[tt], [.30, *edges, .70])
        yield power, score, bands, controls.mean(0), np.array(boundaries)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--rotations', type=int, default=4, choices=range(1, 5))
    args = parser.parse_args()
    d = ev.corpus()
    stable, votes = stable_labels()
    numbers, private, predictions, calibration = [], [], {}, []
    out = ev.ROOT / f'decisions-{args.rotations}'
    out.mkdir(exist_ok=True, parents=True)
    for folder in sorted((ev.ROOT / args.run).iterdir()):
        for power, score, bands, control, limits in rules(folder, d, args.rotations):
            name = f'{folder.name}-{power:g}'
            for k, values in enumerate(limits):
                calibration.append(dict(name=name, fold=k, low=values[0], high=values[1]))
            predictions[name] = np.vstack((score, bands))
            tt = ev.devices(d, name, score, bands)
            # Map only the two thresholds for the stress-test band counts.
            # Movement stays in the original continuous units.
            edges = np.median(limits, 0)
            normalized = np.interp(control, [0., *edges, 1.], [0., .4, .6, 1.])
            moves = changes(control)
            moves.update({k:v for k, v in changes(normalized).items() if not k.endswith('_median')})
            private.append(dict(**tt, **moves))
            flip = np.sum(np.clip(bands[264:524:2], 1, 3) != np.clip(bands[265:524:2], 1, 3))
            for mic in range(2):
                use = np.arange(264+mic, 524, 2)
                numbers.append(dict(name=name, mic=mic, flips=flip,
                                    **metrics(votes.mean(1), score[use], bands[use],
                                              d['seconds'][use]>=10, stable)))
    table = pd.DataFrame(numbers)
    table.to_csv(out / 'speech.csv', index=False, float_format='%.6f')
    pd.DataFrame(private).to_csv(out / 'devices.csv', index=False, float_format='%.6f')
    pd.DataFrame(calibration).to_csv(out / 'calibration.csv', index=False, float_format='%.6f')
    np.savez(out / 'predictions.npz', **predictions)
    print(table.query('mic == 0')[['name','light','middle','heavy','right','false_light','serious',
                                   'reverse','flips','long','mae','stable_light']].round(2).to_string(index=False))


if __name__ == '__main__':
    main()
