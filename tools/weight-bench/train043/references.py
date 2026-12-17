"""Evaluate the two reference rules independently from the ordinary scalar heads."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from probes import metrics, stable_labels
from iterations import changes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('--rotations', type=int, default=4, choices=range(1,5))
    args = parser.parse_args()
    d = ev.corpus()
    stable, votes = stable_labels()
    out = ev.ROOT / f'references-{args.rotations}'
    out.mkdir(exist_ok=True, parents=True)
    stats, private, predictions, fits = [], [], {}, []
    for path in sorted((ev.ROOT / args.run).iterdir()):
        scores, stress = [], []
        for r in range(1, args.rotations+1):
            values, jobs = ev.collect(path, d, r)
            assert len(jobs)==20
            scores.append(values.mean(0))
            fits.extend(jobs)
            for job in jobs:
                with np.load(path / f"r{r}-{job['seed']}-{job['fold']}" / 'stress.npz') as data:
                    assert data['prediction'].shape == (370, 2)
                    stress.append(data['prediction'])
        for col, rule in enumerate(('median','rank')):
            name = path.name+'-'+rule
            pred = np.mean(scores, axis=0)[:, col]
            predictions[name] = pred
            band = np.digitize(pred, ev.EDGES)
            flip = np.sum(np.clip(band[264:524:2], 1, 3) != np.clip(band[265:524:2], 1, 3))
            for mic in range(2):
                use = np.arange(264+mic, 524, 2)
                stats.append(dict(name=name, mic=mic, flips=flip,
                                  **metrics(votes.mean(1), pred[use], band[use], d['seconds'][use]>=10, stable)))
            tt = ev.devices(d, name, pred, band)
            private.append(dict(**tt, **changes(np.mean(stress, axis=0)[:, col])))
    table = pd.DataFrame(stats)
    table.to_csv(out / 'speech.csv', index=False, float_format='%.6f')
    pd.DataFrame(fits).to_csv(out / 'jobs.csv', index=False)
    pd.DataFrame(private).to_csv(out / 'devices.csv', index=False, float_format='%.6f')
    np.savez(out / 'scores.npz', **predictions)
    print(table.query('mic == 0')[['name','light','middle','heavy','right','false_light','serious',
                                   'reverse','flips','long','mae','stable_light']].round(2).to_string(index=False))


if __name__ == '__main__':
    main()
