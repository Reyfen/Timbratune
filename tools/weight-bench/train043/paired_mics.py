"""Paired-device experiment. It does not assume the reference is an ideal voice."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev


def scores(x, old, mode):
    limits = [10., 12.5] if old else [.40, .60]
    valid = lambda z: ((z >= 0) & (z < 20)) if old else np.ones(z.shape, bool)
    y = x[:6]
    def offset(exclude):
        if mode == 'skip':
            return np.zeros(4)
        references = y[[i for i in range(6) if i not in exclude], :, 0]
        bias = np.median(references - references.mean(1, keepdims=True), axis=0)
        return bias - bias.mean()

    result = []
    for label, ix in [('12s',[1, 2]), ('24s',[3]), ('whole',[4])]:
        z = np.stack([y[i][:, ix] - offset([i])[:, None] for i in range(6)])
        widths = np.ptp(z, axis=1)
        codes = np.digitize(z, limits)
        unanimous = (codes == codes[:, :1]).all(1) & valid(z).all(1)
        wrong, same = 0, 0
        for heavy in [4, 5]:
            for light in range(4):
                fix = offset([heavy, light])[:, None]
                a, b = y[heavy][:, ix] - fix, y[light][:, ix] - fix
                # One held pair at a time. Both its recordings are excluded
                # from every decision about microphone offsets.
                wrong += ((a[:, None, :] <= b[None, :, :])[~np.eye(4, dtype=bool)]).sum()
                same += (a <= b).sum()
        result.append(dict(window=label, mode=mode, spread=widths.mean(),
                           same_wrong=same, switched_wrong=wrong, switched_total=96*len(ix),
                           unanimous=unanimous.sum(), all_takes=6*len(ix),
                           preferred_light=((codes[:2] == 0) & valid(z[:2])).sum(),
                           intended_heavy=((codes[4:] == 2) & valid(z[4:])).sum(),
                           captures=8*len(ix)))
    return result


def main():
    rows, duration = [], []
    for path in [ev.ROOT / 'sections/scores-4.npz', ev.ROOT / 'low-10/sections.npz']:
        with np.load(path) as data:
            for model in data.files:
                x = data[model]
                assert x.shape == (8, 4, 5)
                old = model in ('032', '040')
                for mode in ('skip', 'paired'):
                    rows.extend(dict(model=model, **r) for r in scores(x, old, mode))
                cut = [10.,12.5] if old else [.4,.6]
                zones = np.digitize(x, cut)
                if old:
                    zones[(x < 0) | (x >= 20)] = -1
                for label, ix in [('12s',[0,1,2]), ('24s',[3])]:
                    agree = (zones[:, :, ix] == zones[:, :, 4:]) & (zones[:, :, 4:] != -1)
                    duration.append(dict(model=model, window=label, agree=agree.sum(), n=agree.size))
    pd.DataFrame(rows).to_csv(ev.ROOT / 'sections/calibration.csv', index=False, float_format='%.6f')
    pd.DataFrame(duration).to_csv(ev.ROOT / 'sections/duration.csv', index=False)


if __name__ == '__main__':
    main()
