"""Audit same-singer changes including a title-only negative control."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from hybrid import augment
from hybrid_eval import calibration, folds
from accuracy import bootstrap


def joined(path, pairs):
    predicted = np.zeros((len(pairs), 2))
    filled = np.zeros(len(pairs))
    tags = set()
    for (a, b), group in pairs.groupby(['song1', 'song2']):
        with np.load(path / f'{a}-{b}.npz') as raw:
            tags.add(str(raw['tag']))
            assert raw['scores'].shape == (4, 22, 2)
            predicted[group.index] = raw['scores'].mean(0)[group.person] * 9
            filled[group.index] += 1
    assert (filled == 1).all() and len(tags) == 1
    return predicted


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('trials', nargs='+')
    args = parser.parse_args()
    pairs = ev.design()
    d = ev.corpus()
    y = pairs.gap.to_numpy()
    a = (pairs.person * 6 + pairs.song1 - 1).to_numpy() * 2
    b = (pairs.person * 6 + pairs.song2 - 1).to_numpy() * 2
    assert np.allclose((d['y'][a] - d['y'][b])*9, y, atol=1e-5)
    large = np.abs(y) >= 1
    tie = np.abs(y) < 1.e-6
    conflict = large & (y * pairs.st.to_numpy() > 0)
    near = (pairs.st.abs() <= 1).to_numpy() & ~tie
    by_title = pairs.groupby(['song1', 'song2']).gap.transform('sum').to_numpy()
    title = (by_title - y) / 21
    title = np.where(np.abs(title) < 1.e-6, 0., title)
    summary, intervals, saved = [], [], {}
    controls = ev.ROOT / 'cross'
    coefs = calibration(pairs, list(folds(pairs)))
    select = {key: joined(controls / key, pairs) for key in args.trials}
    for path, level in enumerate(['clean', 'medium']):
        ref, _ = augment(pairs, level)
        scores = {'032': ref['release'], '040': d['v040'][a+path] - d['v040'][b+path],
                  '041': .5*(coefs.adaptive*ref['switch'] + coefs.residual*ref['residual']).to_numpy(),
                  'title': title}
        for key, z in select.items():
            scores[key] = z[:, path]
            scores[key+'+041'] = .5*(z[:, path] + scores['041'])
        for key, pred in scores.items():
            saved[f'{key}-{level}'] = pred
            hit = (pred*y > 0) & ~tie
            scaled = pred
            if key == '032':
                scaled = coefs.legacy.to_numpy() * pred
            summary.append(dict(model=key, path=level, order=hit.sum(), large_wrong=(~hit & large).sum(),
                                conflict=hit[conflict].sum(), near=hit[near].sum(),
                                mae=abs(scaled-y).mean() if key != '040' else np.nan,
                                big_mae=abs(scaled-y)[large].mean() if key != '040' else np.nan,
                                no_direction=((pred == 0) & ~tie).sum()))
        f = pairs.assign(**scores)
        for label, valid in [('all', ~tie), ('large', large), ('conflict', conflict), ('near', near)]:
            for row in bootstrap(f[valid], list(scores)):
                intervals.append(dict(path=level, subset=label, **row))
    df = pd.DataFrame(summary)
    df.to_csv(controls / 'summary.csv', index=False, float_format='%.6f')
    pd.DataFrame(intervals).to_csv(controls / 'intervals.csv', index=False, float_format='%.6f')
    np.savez(controls / 'changes.npz', **saved)
    print(df.round(3).to_string(index=False))


if __name__ == '__main__':
    main()
