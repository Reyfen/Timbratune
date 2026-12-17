"""Private virtual interventions on long EARS speech. These have no weight labels."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import subprocess
import time
import os

import numpy as np
import pandas as pd
import pyworld
from scipy import signal
import soundfile as sf

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE), str(BASE / 'train042')]
from acoustic import DATA, OUT, FS, inventory, resample
from confidence_noise import degrade
from timbre_features import extract, session
import prepare

DEST = OUT / 'weight043/controls'
RATE = 44100
CASES = ('clean', 'words', 'medium', 'close', 'pops', 'resynth', 'low', 'high', 'softer', 'brighter')


def source(path):
    x, rate = sf.read(DATA / path)
    assert x.ndim == 1 and len(x) >= 10*rate
    return resample(x, rate, RATE)


def color(x, frequencies, gain):
    fir = signal.firwin2(1025, frequencies, 10**(np.array(gain)/20), fs=RATE)
    return signal.fftconvolve(x, fir, mode='same')


def controls(index, paths):
    x = source(paths[0])
    key = f'long{index}'
    yield 'clean', x
    yield 'words', source(paths[1])
    yield 'medium', degrade(x, 'medium', index % 4, key, key)
    yield 'close', color(x, [0, 100, 220, 500, RATE/2], [9, 9, 5, 0, 0])
    # Short air bursts. This is a deliberately simplified mic-pop stressor.
    rng = np.random.default_rng(index + 430)
    z = x.copy()
    for i in np.linspace(.1, .9, 8):
        start = int(i*len(z))
        n = int(.075*RATE)
        burst = signal.sosfilt(signal.butter(4, 170, fs=RATE, output='sos'), rng.normal(size=n))
        burst *= np.hanning(n)
        z[start:start+n] += 1.6*abs(x).max()*burst/abs(burst).max()
    yield 'pops', z
    # Hold the spectral envelope and aperiodicity estimates fixed across the
    # three vocoded versions. Always compare against vocoded unshifted audio.
    v = resample(x, RATE)
    f, t = pyworld.dio(v, FS, f0_floor=70, f0_ceil=500)
    f = pyworld.stonemask(v, f, t, FS)
    sp = pyworld.cheaptrick(v, f, t, FS, f0_floor=70)
    ap = pyworld.d4c(v, f, t, FS, fft_size=2*(sp.shape[1]-1))
    for label, amount in [('resynth', 0), ('low', -5), ('high', 5)]:
        yield label, resample(pyworld.synthesize(f*(2**(amount/12)), sp, ap, FS), FS, RATE)
    for label, db in [('softer', -6), ('brighter', 6)]:
        yield label, color(x, [0, 750, 2400, RATE/2], [0, 0, db, db])


def build(job):
    index, paths = job
    folder = DEST / str(index)
    folder.mkdir(exist_ok=True, parents=True)
    if all((folder / f'{label}.npz').exists() for label in CASES):
        return index
    reg = session()
    with TemporaryDirectory(dir=folder) as temp:
        temp = Path(temp)
        for label, x in controls(index, paths):
            x = x / max(1., abs(x).max()/.93)
            x.astype('<f8').tofile(temp / (label + '.pcm'))
        for version in ('032', '040'):
            runner = OUT / version / 'probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll'
            dest = temp / version
            dest.mkdir()
            subprocess.run(['dotnet', str(runner), str(temp), str(dest)], cwd=runner.parent, check=True)
        prepare.DEST = temp
        for label in CASES:
            x = np.fromfile(temp / (label+'.pcm'), dtype='<f8')
            rows = pd.read_csv(temp / '040' / (label+'.csv'))
            old = pd.read_csv(temp / '032' / (label+'.csv'))
            y = resample(x, RATE)
            prepare.feature(label, x, extract(y, reg), rows)
            with np.load(temp / (label+'.npz')) as feats:
                np.savez(temp / 'out.npz', **feats, v032=old.legacy.mean(), hz=rows.f0.median())
            os.replace(temp / 'out.npz', folder / (label+'.npz'))
    return index


def jobs():
    inv = inventory().query("source=='ears' and style=='regular' and duration_s>=10")
    for person, rows in inv.groupby('speaker_uid'):
        index = int(person[-3:])
        if index <= 70:
            continue
        take = rows[rows.text_id.isin(['sentences_22', 'sentences_23'])].sort_values('text_id')
        if len(take) < 2:
            take = rows.sort_values('text_id').tail(2)
        assert len(take) == 2 and take.text_id.nunique() == 2
        yield index, list(take.audio_path)


if __name__ == '__main__':
    start = time.monotonic()
    work = list(jobs())
    print(len(work), 'speakers', len(CASES), 'conditions')
    with ProcessPoolExecutor(3) as pool:
        for index in pool.map(build, work):
            print(index, 'elapsed %.1fs' % (time.monotonic()-start))
