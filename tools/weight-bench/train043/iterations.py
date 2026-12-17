"""Aggregate independent speaker rotations and read off robustness on 37 new speakers."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from probes import metrics, stable_labels
from controls import CASES


def changes(values):
    z = values.reshape(-1, len(CASES))
    bands = np.digitize(z, [.40, .60])
    record = {}
    for case in CASES[1:]:
        a, b = CASES.index(case), CASES.index('resynth') if case in ('low', 'high') else 0
        record[case] = int((bands[:, a] != bands[:, b]).sum())
        record[case+'_median'] = np.median(abs(z[:, a] - z[:, b]))
    return record


def joint(run, name, d, rotations):
    preds, controls = [], []
    path = ev.ROOT / run / name
    for r in range(1, rotations+1):
        cv, jobs = ev.collect(path, d, r)
        if len(jobs) != 20:
            raise ValueError(f'Incomplete {name} rotation {r}')
        preds.append(cv[:, :, 1].mean(0))
        stress = []
        for fit in jobs:
            with np.load(path / f"r{r}-{fit['seed']}-{fit['fold']}" / 'stress.npz') as data:
                stress.append(data['prediction'])
        controls.append(np.mean(stress, 0))
    return np.array(preds), np.array(controls)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--rotations', default=1, type=int)
    args = parser.parse_args()
    d = ev.corpus()
    stable, votes = stable_labels()
    out = ev.ROOT / f'audit-{args.run}-{args.rotations}'
    out.mkdir(exist_ok=True, parents=True)
    records, checks, estimates = [], [], {}
    pairs = ev.design()
    for path in sorted((ev.ROOT / args.run).iterdir()):
        name = path.name
        pred, interventions = joint(args.run, name, d, args.rotations)
        estimates[name] = pred
        for r in range(args.rotations + 1):
            score = pred[r-1] if r else pred.mean(0)
            z = interventions[r-1] if r else interventions.mean(0)
            label = np.digitize(score, ev.EDGES)
            tt = ev.devices(d, name, score, label)
            checks.append(dict(rotation=r, **tt, **changes(z)))
            table = ev.compare(d, pairs, name, score, label)
            for mic in range(2):
                use = np.arange(264+mic, 524, 2)
                row = metrics(votes.mean(1), score[use], label[use], d['seconds'][use]>=10, stable)
                song = next(v for v in table if v['group'] == 'songs' and v['mic'] == mic)
                records.append(dict(model=name, rotation=r, mic=mic, **row,
                                    order=song['order'], reversed_big=song['large_wrong'],
                                    wrong_pitch_correct=song['conflict'], paired_mae=song['gap_mae']))
    a, b = pd.DataFrame(records), pd.DataFrame(checks)
    a.to_csv(out / 'metrics.csv', index=False, float_format='%.6f')
    b.to_csv(out / 'checks.csv', index=False, float_format='%.6f')
    np.savez(out / 'scores.npz', **estimates)
    print(a.query('mic == 0 and rotation == 0')
          [['model','light','middle','heavy','right','false_light','serious','long','mae','stable_light',
            'order','reversed_big','wrong_pitch_correct']].round(2).to_string(index=False))
    print(b.query('rotation == 0')[['model','same_mic','agree','preferred_light','heavy','words','medium',
                                  'close','pops','low','high','high_median']].round(3).to_string(index=False))


if __name__ == '__main__':
    main()
