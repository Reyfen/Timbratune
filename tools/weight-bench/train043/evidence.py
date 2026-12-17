"""Paired direction evidence, uncertainty, and broad speech baselines."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from probes import stable_labels
from accuracy import bootstrap


def speech(folder):
    d = ev.corpus()
    meta = pd.read_csv(ev.BASE / 'obj/vi.tsv', sep='\t')
    keys = meta.wav_path.map(lambda p: Path(p).stem)
    simulated = pd.read_csv(ev.BASE / 'obj/noisy_vi.csv').set_index('rec_id').loc[keys]
    original = pd.read_csv(ev.BASE / 'obj/manual_extra.csv').set_index('rec_id').loc[keys]
    assert np.allclose(original.legacy, d['v032'][264:524:2])
    stable, votes = stable_labels()
    s = np.digitize(votes.mean(1), [.4, .6])
    details = []
    estimators = {}
    for key in ['032', '040']:
        raw = d['v'+key][264:524].copy().reshape(-1, 2)
        if key == '032':
            raw[:, 1] = simulated.legacy.to_numpy()
        zones = np.digitize(raw, [10, 12.5])
        zones[(raw < 0) | (raw >= 20)] = -1
        estimators[key] = zones
    for name, score, label in ev.baseline(d):
        estimators[name] = np.clip(label[264:524].reshape(-1, 2)-1, 0, 2)
    with np.load(folder / 'predictions.npz') as data:
        for name in data.files:
            estimators[name] = np.clip(data[name][1, 264:524].reshape(-1, 2)-1, 0, 2).astype(int)
    rng = np.random.default_rng(4307)
    resample = rng.integers(0, len(s), size=(10000, len(s)))
    for mic in range(2):
        long = d['seconds'][264:524:2] >= 10
        reference = estimators['032'][:, mic] == s
        for model, both in estimators.items():
            z = both[:, mic]
            same = z == s
            fail = (abs(s-z)==2) & (z>=0)
            gain = same.astype(float)-reference
            ci = 100*np.percentile(gain[resample].mean(1), [2.5, 97.5])
            details.append(dict(model=model, mic=mic, correct=same.sum(), gain_low=ci[0],
                                gain_high=ci[1], opposite=fail.sum(), invalid=(z<0).sum(),
                                light=same[s==0].sum(), middle=same[s==1].sum(), heavy=same[s==2].sum(),
                                false_light=((z==0) & (s!=0)).sum(), stable_light=same[(s==0)&stable].sum(),
                                stable_correct=same[stable].sum(), long=same[long].sum(),
                                long_light=same[long & (s==0)].sum(), long_opposite=fail[long].sum(),
                                long_invalid=(z[long]<0).sum(), flips=(both[:, 0] != both[:, 1]).sum()))
    pd.DataFrame(details).to_csv(folder / 'broad.csv', index=False, float_format='%.4f')


def direction():
    f = ev.design()
    y = f.gap.to_numpy()
    valid = abs(y)>1.e-6
    large = abs(y)>=1
    raw = ev.ROOT / 'cross'
    rows, intervals = [], []
    with np.load(raw / 'changes.npz') as data:
        for condition in ['clean','medium']:
            x = data['richer-'+condition]
            h = data['041-'+condition]
            alt = data['recheck-'+condition]
            agree = x*h > 0
            mean = (x+h)/2
            average = (x+alt)/2
            paired = (h+average)/2
            agreement = (h*average > 0)
            comparisons = {'release': data['032-'+condition], 'hybrid041': h,
                           'pretrained': x, 'rerun': alt, 'eight': average, 'assisted': paired}
            f2 = f.assign(**comparisons)
            for label, valid_ids in [('all',valid),('large', large),('agree', valid & agreement),
                                    ('large_agree',large & agreement)]:
                for result in bootstrap(f2[valid_ids], list(comparisons)):
                    intervals.append(dict(input=condition, subset=label, **result))
            # Repeated training uses the same recordings. It is not a new sample.
            for name, pred in [('richer', x), ('repeat', alt), ('hybrid', mean), ('both_runs', average),
                               ('assisted', paired)]:
                agree = agreement if name in ('both_runs','assisted') else (alt*h>0 if name=='repeat' else x*h>0)
                tests = {'all': valid, 'small': valid & ~large, 'large': large, 'agree': valid & agree,
                         'split': valid & ~agree, 'large_agree': large & agree, 'large_split': large & ~agree,
                         'same_retraining_sign': valid & (x*alt>0), 'pitch_agrees': large & (y*f.st.values<0),
                         'pitch_conflicts': large & (y*f.st.values>0)}
                for label, mask in tests.items():
                    aligned = pred[mask]*y[mask] > 0
                    rows.append(dict(input=condition, model=name, subset=label, n=mask.sum(),
                                     singers=f.person[mask].nunique(), correct=aligned.sum(),
                                     wrong=(~aligned).sum(), pct=100*aligned.mean(),
                                     mae=abs(y[mask]-pred[mask]).mean()))
    pd.DataFrame(rows).to_csv(raw / 'evidence.csv', index=False, float_format='%.5f')
    pd.DataFrame(intervals).to_csv(raw / 'paired.csv', index=False, float_format='%.5f')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--rotations', type=int, default=4)
    args = parser.parse_args()
    speech(ev.ROOT / f'decisions-{args.rotations}')
    direction()
