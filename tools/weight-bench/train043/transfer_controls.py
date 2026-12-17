"""Additional independent evaluation of the frozen representation on long speech."""
from pathlib import Path
import sys
import time
import os

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controls
from represent import load, encode, ROOT, resample


def main():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(2)
    if device == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.23)
    net = load(device)
    dest = ROOT / 'control-features'
    dest.mkdir(exist_ok=True, parents=True)
    start = time.monotonic()
    for person, paths in controls.jobs():
        for j, (case, x) in enumerate(controls.controls(person, paths)):
            assert case == controls.CASES[j]
            i = (person-71)*len(controls.CASES)+j
            out = dest / f'{i:03d}.npy'
            if out.exists():
                continue
            with np.load(controls.DEST / str(person) / (case+'.npz')) as file:
                assert abs(float(file['seconds']) - len(x)/44100) < .001
            x = x / max(1., abs(x).max()/.93)
            feats = encode(net, resample(x, 44100), device)
            with out.with_suffix('.tmp').open('wb') as f:
                np.save(f, feats)
            os.replace(out.with_suffix('.tmp'), out)
        print(person, 'elapsed %.1fs' % (time.monotonic()-start))


if __name__ == '__main__':
    main()
