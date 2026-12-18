"""One-off local comparison of two attempts on the same mic. Neither saved nor played."""
from pathlib import Path
import sys
import numpy as np
from source_features import track
from channels import resample
from examples410 import score
from freeze import verify
from drift410 import BOTH,external,from_disk
from replay49 import signal
from protect410 import ROOT,GUARD,infer
from relative410 import relative


def compare(first,second):
    verify()
    waves = [signal(p) for p in (first,second)]
    for v in waves:
        f,_ = track(resample(v,44100))
        if not ((f>=70)&(f<=600)).any():
            raise ValueError('No usable periodic frames in one of the files')
    d = score(waves)
    if not all(np.isfinite(d[k]).all() for k in ('x','phase','base')):
        raise ValueError('One recording has insufficient usable speech')
    key = (ROOT/'relative.txt').read_text(encoding='utf-8').strip()
    change = np.diff(relative(d)[key]).item()
    print('Research comparison only. Use the same speaker, microphone, position and words.')
    print('No personal calibration applied. A higher score means heavier on the 1–7 scale.')
    if min(d['seconds'])<10:
        print('Short sample. Treat this as a preview.')
    print('                         Earlier      Later     Change')
    for label,q in [('0.4.9 adjusted',d['base']),('Protected estimate',infer(d)[GUARD]),
                    ('Midpoint + mic ×½',external(d,from_disk())[BOTH])]:
        print(f'{label:22} {q[0]:9.3f} {q[1]:10.3f} {q[1]-q[0]:+10.3f}')
    print(f'Measured pitch change {12*np.diff(d["x"][:,0]).item():+.2f} semitones')
    print(f'Separate tracking signal {change:+.3f} (positive means heavier, uncalibrated units)')
    if change*np.diff(d['base']).item()<0:
        print('The direction disagrees with subtraction. Treat it as uncertain.')


if __name__=='__main__':
    compare(*map(Path,sys.argv[1:]))
