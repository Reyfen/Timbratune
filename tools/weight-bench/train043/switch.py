"""Evaluate content-held-out estimators with a one-semitone routing rule."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from magnitude import raw
from accuracy import bootstrap


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('trials', nargs='+')
    args = parser.parse_args()
    pairs = ev.design()
    y = pairs.gap.to_numpy()
    valid = abs(y) > 1.e-6
    near = pairs.st.abs().to_numpy() <= 1
    big = abs(y) >= 1
    pitch = big & (pairs.st.to_numpy()*y > 0)
    root = ev.ROOT / 'cross'
    with np.load(root / 'changes.npz') as data:
        raw_scores = {key: data[key] for key in data.files}
    rows, intervals = [], []
    outputs = {}
    for path in ('clean', 'medium'):
        frames, _ = raw(path)
        # Each path gets its own tracker result. No clean pitch on the other path.
        semitones = {key: 12*np.median(z[:, -1]) for key, z in frames.items()}
        close = ((pairs.a.map(semitones)-pairs.b.map(semitones)).abs() <= 1).to_numpy()
        methods = {k: raw_scores[k+'-'+path] for k in ('032', '040', '041', 'title')}
        title_wrong = big & (y*methods['title'] <= 0)
        for key in args.trials:
            net = raw_scores[key+'-'+path]
            combined = (net + methods['041'])/2
            methods[key] = net
            methods[key+'+041'] = combined
            methods[key+'-switch'] = np.where(close, methods['041'], net)
            methods[key+'-assist'] = np.where(close, methods['041'], combined)
        for name, pred in methods.items():
            outputs[name+'-'+path] = pred
            hit = pred*y > 0
            rows.append(dict(path=path, model=name, right=hit[valid].sum(), large_wrong=(~hit & big).sum(),
                             near=hit[near & valid].sum(), conflict=hit[pitch].sum(),
                             title_conflict=hit[title_wrong].sum(), title_n=title_wrong.sum(),
                             mae=abs(y-pred).mean() if name not in ('032','040') else np.nan,
                             large_mae=abs(y-pred)[big].mean() if name not in ('032','040') else np.nan))
        for label, mask in [('all', valid), ('large', big), ('conflict', pitch), ('title', title_wrong)]:
            for row in bootstrap(pairs.assign(**methods)[mask], list(methods)):
                intervals.append(dict(path=path, subset=label, **row))
    out = pd.DataFrame(rows)
    out.to_csv(root / 'switch.csv', index=False, float_format='%.6f')
    pd.DataFrame(intervals).to_csv(root / 'switch-intervals.csv', index=False, float_format='%.6f')
    np.savez(root / 'routed.npz', **outputs)
    print(out.round(3).to_string(index=False))


if __name__ == '__main__':
    main()
