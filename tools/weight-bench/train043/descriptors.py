"""Sensitivity to using the separately rated thin descriptor vs thick."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from content import joined
from songs import labels


def pack():
    d = ev.corpus()
    songs = labels().sort_values(['singer', 'song'])
    assert np.allclose((songs.thick.values-1)/9, d['y'][:264:2])
    thin = np.zeros_like(d['y'])
    thin[:264] = np.repeat(songs.thin.values, 2)
    np.save(ev.ROOT / 'thin.npy', thin)


def main():
    d = ev.design()
    thick, thin = d.gap.to_numpy(), d.thin.to_numpy()  # design() reverses thin
    root = ev.ROOT / 'cross'
    rows = []
    with np.load(root / 'changes.npz') as data:
        for i, mic in enumerate(['clean','medium']):
            names = ('032','040','041','recheck','full-branches')
            v = {k: data[k+'-'+mic] for k in names}
            v['assisted'] = (data['richer-'+mic] + v['recheck'] + 2*v['041'])/4
            for name in ['thin-richer','dual-richer','dual-branches']:
                if (root / name / '5-6.npz').exists():
                    v[name] = joined(root / name, d)[:, i]
                    v[name+'+041'] = .5*(v[name] + v['041'])
            both = (abs(thick)>=1) & (abs(thin)>=1) & (thick*thin>0)
            for label, target in [('thick',thick),('reverse_thin',thin)]:
                for key, pred in v.items():
                    good = pred*target>0
                    large = abs(target)>=1
                    use = abs(target)>1.e-6
                    rows.append(dict(input=mic, target=label, model=key, right=good[use].sum(), n=use.sum(),
                                     wrong_large=(~good[large]).sum(), n_large=large.sum(),
                                     wrong_agree=(~good[both]).sum(), n_agree=both.sum()))
    table = pd.DataFrame(rows)
    table.to_csv(root / 'descriptors.csv', index=False)
    print(table.pivot(index='model', columns=['input','target'], values='wrong_large').to_string())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--pack', action='store_true')
    if parser.parse_args().pack:
        pack()
    else:
        main()
