"""Count both advice and uncertainty. All calibration cases are virtual."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controls as c
from controls import CASES
from hybrid_eval import calibration, residual_model, design, linear_fit, PROJ, predict, matched, analyze

ROOT = c.OUT / 'weight043'
LIMIT = .2


def features(job):
    i, paths = job
    dest = ROOT / 'controls' / str(i) / 'frames.npz'
    if dest.exists():
        return i
    result = {}
    for key, x in c.controls(i, paths):
        signal = c.resample(x / max(1., abs(x).max()/.93), 44100)
        _, z = analyze(signal, c.FS)
        assert len(z) >= 8
        result[key] = z[np.linspace(0,len(z)-1,180).astype(int), :13]
        result[key+'_st'] = 12*np.median(z[:, -1])
    np.savez(dest, **result)
    return i


def control_pairs(run):
    examples = []
    with np.load(ROOT / f'audit-{run}-4/scores.npz') as data:
        assert data['richer'].shape == (4,556)
    for p in (ROOT / run / 'richer').glob('r*-*-*/stress.npz'):
        with np.load(p) as data:
            examples.append(data['prediction'])
    assert len(examples) == 80
    large = np.mean(examples, 0).reshape(37, len(CASES))
    w = linear_fit()[0]
    residual = residual_model()
    pairs = design()
    scale = calibration(pairs, [(0, np.arange(len(pairs)))]).iloc[0]
    rows = []
    for i in range(71, 108):
        folder = ROOT / 'controls' / str(i)
        release, pitch, frames, projection = [], [], [], []
        with np.load(folder / 'frames.npz') as frame:
            for case in CASES:
                with np.load(folder / (case+'.npz')) as file:
                    release.append(float(file['v032']))
                    projection.append(file['cam'] @ residual)
                pitch.append(float(frame[case+'_st']))
                v = frame[case]
                frames.append(np.column_stack([v@w, v@PROJ]))
        for j, case in enumerate(CASES[1:], 1):
            ref = CASES.index('resynth') if case in ('low', 'high') else 0
            st = pitch[j]-pitch[ref]
            delta = matched(frames[j], frames[ref]) if abs(st)<=1 else 0.
            h = float(predict(release[j]-release[ref], delta, st, projection[j]-projection[ref],
                              scale.adaptive, scale.residual))
            n = 9*(large[i-71,j]-large[i-71,ref])
            rows.append(dict(case=case, assisted=(h+n)/2, agree=h*n>0,
                             legacy=scale.legacy*(release[j]-release[ref]), neural=n, hybrid=h))
    t = pd.DataFrame(rows)
    t['notice'] = t.agree & (abs(t.assisted) >= LIMIT)
    t['release_notice'] = abs(t.legacy) >= LIMIT
    t.to_csv(ROOT / 'controls/guard-pairs.csv', index=False)
    return t


def main():
    run = sys.argv[1]
    with ProcessPoolExecutor(3) as pool:
        for i in pool.map(features, c.jobs()):
            print(i, flush=True)
    t = control_pairs(run)
    df = t.groupby('case').agg(agree=('agree','sum'), notice=('notice','sum'),
                              release_notice=('release_notice','sum'),
                              abs_median=('assisted', lambda v: abs(v).median()))
    df.to_csv(ROOT / 'controls/guard.csv')
    print(df.round(3).to_string())
    d = design()
    y = d.gap.to_numpy()
    rows = []
    with np.load(ROOT / 'cross/changes.npz') as data:
        for mic in ('clean','medium'):
            h = data['041-'+mic]
            n = .5*(data['richer-'+mic]+data['recheck-'+mic])
            combined = (n+h)/2
            agree = n*h > 0
            for label, valid in [('all', abs(y) > 1.e-6), ('large', abs(y)>=1)]:
                for group, mask in [('different signs', ~agree), ('small estimate', agree & (abs(combined)<LIMIT)),
                                    ('advise', agree & (abs(combined)>=LIMIT))]:
                    use = valid & mask
                    right = (combined[use]*y[use] > 0).sum()
                    rows.append(dict(input=mic, subset=label, group=group, n=use.sum(),
                                     correct=right, wrong=use.sum()-right))
    report = pd.DataFrame(rows)
    print(report.to_string(index=False))
    report.to_csv(ROOT / 'cross/guard.csv', index=False)


if __name__ == '__main__':
    main()
