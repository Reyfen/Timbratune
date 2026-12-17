"""Compare abstention rules with identical denominators across recordings."""
from pathlib import Path
import sys
import argparse

import numpy as np
from direction import supported
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from controls import CASES
import evaluate as ev


def candidates(h, n, c):
    z = (h+n)/2
    agree = n*h>0
    base = agree & (abs(z)>=.2)
    include = (z*c>0)
    return dict(raw=np.isfinite(z), agree=agree, minimum=base,
                independent=base & (abs(h)>=.1) & (abs(n)>=.1),
                supported=base & include, protected=supported(h,n,c),
                three=agree & include, vote=include & (abs(z)>=.2))


def signed(stress):
    a = stress.reshape(37, len(CASES))
    return np.column_stack([9*(a[:, j]-a[:, CASES.index('resynth') if label in ('high','low') else 0])
                            for j, label in enumerate(CASES[1:], 1)]).ravel()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run')
    run = parser.parse_args().run
    d = ev.design()
    y = d.gap.to_numpy()
    rows = []
    with np.load(ev.ROOT / 'cross/changes.npz') as data:
        for path in ('clean','medium'):
            h = data['041-'+path]
            n = (data['richer-'+path] + data['recheck-'+path])/2
            c = data['full-conv-'+path]
            z = (h+n)/2
            for key, use in candidates(h, n, c).items():
                a = use & (abs(y)>1.e-6)
                b = use & (abs(y)>=1.)
                hit = y*z>0
                rows.append(dict(input=path, rule=key, n=a.sum(), correct=hit[a].sum(),
                                 wrong=(~hit[a]).sum(), large=b.sum(), large_wrong=(~hit[b]).sum()))
    result = pd.DataFrame(rows)
    result.to_csv(ev.ROOT / 'cross/advice.csv', index=False)
    print(result.to_string(index=False))
    stress = pd.read_csv(ev.ROOT / 'controls/guard-pairs.csv')
    estimates = []
    for path in (ev.ROOT / run / 'conv').glob('r*-*-*/stress.npz'):
        with np.load(path) as a:
            estimates.append(a['prediction'])
    assert len(estimates)==80
    assert np.array_equal(stress.case.values, np.tile(CASES[1:], 37))
    gates = candidates(stress.hybrid.values, stress.neural.values, signed(np.mean(estimates, 0)))
    counts = pd.DataFrame(gates).groupby(stress.case).sum()
    counts.to_csv(ev.ROOT / 'controls/advice.csv')
    print(counts.to_string())
    tt = pd.read_csv(ev.ROOT / 'personal-pairs.csv')
    with np.load(ev.ROOT / 'sections/scores-4.npz') as a:
        scores = a['conv'][:, :, 4]
    delta = 9*(scores[tt.heavy, tt.mic2]-scores[tt.light, tt.mic1])
    gates = candidates(tt.hybrid.values, tt.neural.values, delta)
    t = pd.DataFrame(gates).groupby(tt.same).sum()
    t.to_csv(ev.ROOT / 'sections/advice.csv')
    print(t.to_string())


if __name__ == '__main__':
    main()
