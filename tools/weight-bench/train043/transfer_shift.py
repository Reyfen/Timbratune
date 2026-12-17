"""Extract frozen WavLM features for speaker-fold F0 consistency training."""
from pathlib import Path
import sys
import time
import os

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import intervene
from represent import load, encode, ROOT, resample, OUT


def main():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(2)
    if device == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.23)
    net = load(device)
    dest = ROOT / 'shift-features'
    dest.mkdir(exist_ok=True, parents=True)
    start = time.monotonic()
    c = intervene.common
    for i, name in enumerate(pd.read_csv(OUT / 'vi.tsv', sep='\t').wav_path):
        signal, fs = c.sf.read(OUT / 'libri' / Path(name).name)
        x = resample(signal, fs)
        f, t = c.pyworld.dio(x, c.FS, f0_floor=70, f0_ceil=500)
        f = c.pyworld.stonemask(x, f, t, c.FS)
        sp = c.pyworld.cheaptrick(x, f, t, c.FS, f0_floor=70)
        ap = c.pyworld.d4c(x, f, t, c.FS, fft_size=2*(sp.shape[1]-1))
        amount = np.random.default_rng(i+4319).uniform(3., 7.)
        for j, shift in enumerate((0., -amount, amount)):
            out = dest / f'{3*i+j:03d}.npy'
            if out.exists():
                continue
            y = c.pyworld.synthesize(f*(2**(shift/12)), sp, ap, c.FS)
            z = resample(y, c.FS, c.RATE)
            z /= max(1., abs(z).max()/.93)
            feats = encode(net, resample(z, c.RATE), device)
            with out.with_suffix('.tmp').open('wb') as h:
                np.save(h, feats)
            os.replace(out.with_suffix('.tmp'), out)
        if i % 10 == 9:
            print(i+1, 'elapsed %.1fs' % (time.monotonic()-start))


if __name__ == '__main__':
    main()
