"""Independent virtual pitch, resonance and spectral tilt controls for long EARS speech."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import time
import numpy as np
import pyworld
from prepare45 import ROOT, signal_features, jobs
from train043.controls import source
from acoustic import FS,resample
from source_features import track

CELLS = list(product([-5,0,5],[.90,1.,1.10],[-6,0,6]))


def worker(job):
    index,paths = job
    dest = ROOT/'factorial'/f'{index}.npz'
    if dest.exists():
        return index
    x = np.ascontiguousarray(resample(source(paths[0]),44100),dtype=float)
    f,t = track(x)
    envelope = pyworld.cheaptrick(x,f,t,FS,f0_floor=70)
    ap = pyworld.d4c(x,f,t,FS,fft_size=2*(envelope.shape[1]-1))
    freqs = np.linspace(0,FS/2,envelope.shape[1])
    slope = np.clip(np.log2(np.maximum(freqs,500.)/500.)/2.5,0.,1.)
    warped = {warp:np.stack([np.interp(freqs/warp,freqs,row) for row in envelope])
              for warp in [.9,1.,1.1]}
    rows = []
    for semitones,warp,boost in CELLS:
        sp = warped[warp]*(10**(boost*slope/10.))
        v = pyworld.synthesize(f*(2**(semitones/12)),sp,ap,FS)
        v = resample(v,FS,44100)
        rows.append(signal_features(v/max(1.,abs(v).max()/.93)))
    tmp = dest.with_suffix('.tmp')
    with tmp.open('wb') as file:
        np.savez(file,cells=CELLS,**{k:np.stack([v[k] for v in rows]) for k in rows[0]})
    tmp.replace(dest)
    return index


if __name__=='__main__':
    (ROOT/'factorial').mkdir(exist_ok=True,parents=True)
    start = time.monotonic()
    with ProcessPoolExecutor(5) as pool:
        for i,k in enumerate(pool.map(worker,jobs()),1):
            print(i,k,round(time.monotonic()-start,1),flush=True)
