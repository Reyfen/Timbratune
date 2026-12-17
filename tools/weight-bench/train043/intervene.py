"""Additional same-envelope F0 controls. No human ratings assigned to them."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import time
import subprocess
import os

import numpy as np
import pandas as pd
import pyworld
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controls as common

DEST = common.OUT / 'weight043/interventions'
CASES = ('base', 'down', 'up')
REG = None


def one(task):
    global REG
    i, name = task
    out = DEST / f'{i:03d}'
    out.mkdir(exist_ok=True, parents=True)
    if all((out / (label+'.npz')).is_file() for label in CASES):
        return i
    if REG is None:
        REG = common.session()
    signal, fs = sf.read(common.OUT / 'libri' / Path(name).name)
    x = common.resample(signal, fs)
    f, t = pyworld.dio(x, common.FS, f0_floor=70, f0_ceil=500)
    f = pyworld.stonemask(x, f, t, common.FS)
    sp = pyworld.cheaptrick(x, f, t, common.FS, f0_floor=70)
    ap = pyworld.d4c(x, f, t, common.FS, fft_size=2*(sp.shape[1]-1))
    # Vary intervention amount. Test speakers always have a fixed +/-5 stress.
    amount = np.random.default_rng(i+4319).uniform(3., 7.)
    with TemporaryDirectory(dir=out) as name:
        work = Path(name)
        for label, shift in zip(CASES, (0., -amount, amount)):
            y = pyworld.synthesize(f*(2**(shift/12)), sp, ap, common.FS)
            z = common.resample(y, common.FS, common.RATE)
            z /= max(1., abs(z).max()/.93)
            z.astype('<f8').tofile(work / (label+'.pcm'))
        dll = common.prepare.DLL
        subprocess.run(['dotnet', str(dll), str(work), str(work)], cwd=dll.parent, check=True)
        common.prepare.DEST = work
        for label in CASES:
            z = np.fromfile(work / (label+'.pcm'), dtype='<f8')
            rows = pd.read_csv(work / (label+'.csv'))
            if rows.empty:
                # Missing harmonic measurements exclude this triplet from the penalty.
                np.savez(work / (label+'.npz'), missing=True)
            else:
                cam = common.extract(common.resample(z, common.RATE), REG)
                common.prepare.feature(label, z, cam, rows)
            os.replace(work / (label+'.npz'), out / (label+'.npz'))
    return i


if __name__ == '__main__':
    items = list(enumerate(pd.read_csv(common.OUT / 'vi.tsv', sep='\t').wav_path))
    start = time.monotonic()
    with ProcessPoolExecutor(3) as pool:
        for i in pool.map(one, items):
            if (i+1) % 10 == 0:
                print(i+1, 'elapsed %.1fs' % (time.monotonic()-start))
