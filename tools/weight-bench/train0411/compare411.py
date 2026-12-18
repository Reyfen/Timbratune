"""Compare two local takes with the bench models. No microphone capture or playback."""
from pathlib import Path
import sys
import numpy as np
from source_features import track
from channels import resample
from examples410 import score
from replay49 import signal
from freeze import verify
from drift410 import BOTH,external,from_disk
from absolute411 import infer
from cue411 import apply
from adaptive411 import append,train
from support411 import evaluate
from report411 import models,TRACK


def estimates(d):
    x = np.c_[d['x'],d['phase']]
    b = d['base']
    p = external(d,from_disk())[BOTH]
    scores = {'adjusted':b,BOTH:p,**infer(x,b),**apply(x,p)}
    # Fit only on the prepared control/teacher archives. Neither input updates the fit.
    r = append(x,b,train()[0])[None]
    shifts = evaluate(r)
    return scores,{k:v.item() for k,v in shifts.items()}


def compare(first,second):
    verify()
    waves = [signal(p) for p in (first,second)]
    for v in waves:
        f,_ = track(resample(v,44100))
        if not ((f>=70)&(f<=600)).any():
            raise ValueError('No usable periodic frames in one of the files')
    d = score(waves)
    if not all(np.isfinite(d[k]).all() for k in ('x','phase','base')):
        raise ValueError('Insufficient usable speech')
    scores,shifts = estimates(d)
    print('Offline research only. Compare one person with the same words, microphone and position.')
    print('Calibration skipped. Positive changes mean heavier.')
    if min(d['seconds'])<10:
        print('At least one take is under ten seconds. Treat this as a preview.')
    print('Absolute estimate (1 to 7)         Earlier     Later     Change')
    for key,label in models().items():
        a,b = scores[key]
        print(f'{label:<33} {a:8.3f} {b:9.3f} {b-a:+10.3f}')
    print(f'Measured pitch change {12*np.diff(d["x"][:,0]).item():+.2f} semitones')
    print('Separate change estimates in uncalibrated units')
    for key,label in TRACK.items():
        print(f'{label:<33} {shifts[key]:+8.3f}')
    if min(shifts.values())<0<max(shifts.values()):
        print('The research variants disagree on direction.')
    print('Agreement alone cannot establish confidence.')


if __name__=='__main__':
    compare(*map(Path,sys.argv[1:]))
