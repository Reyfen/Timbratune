"""Add controlled pitch-only and envelope-only shifts to the training and test speech."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import pyworld
import soundfile as sf
from source_features import track, simplify, FS
from common import OUT, ROOT
from acoustic import resample

CASES = ['reference','pitch_down','pitch_up','larger','smaller']


def generate(x):
    f,t = track(x)
    envelope = pyworld.cheaptrick(x,f,t,FS,f0_floor=70)
    ap = pyworld.d4c(x,f,t,FS,fft_size=2*(envelope.shape[1]-1))
    for scale,warp in [(1.,1.), (2**(-5/12),1.), (2**(5/12),1.), (1.,.90),(1.,1.10)]:
        env = envelope
        if warp!=1.:
            # Shift spectral-envelope peaks without rescaling time or the F0 track.
            bins = np.arange(envelope.shape[1])
            env = np.stack([np.interp(bins/warp,bins,row) for row in envelope])
        y = pyworld.synthesize(f*scale,env,ap,FS)
        yield simplify(y)


def worker(job):
    i,name = job
    dest = ROOT/'shifts'/f'{i}.npz'
    if not dest.exists():
        x,sr = sf.read(OUT/'libri'/Path(name).name)
        v = np.ascontiguousarray(resample(resample(x,sr,44100),44100),dtype=float)
        results = list(generate(v))
        np.savez(dest,**{k: np.stack([r[k] for r in results]) for k in results[0]})
    return i


def load():
    rows = []
    for i in range(130):
        with np.load(ROOT/'shifts'/f'{i}.npz') as raw:
            rows.append({k:raw[k] for k in raw.files})
    data = {k:np.stack([r[k] for r in rows]) for k in rows[0]}
    data['source'] = np.concatenate([data['reduced'],data['detail']],axis=2)
    return data


if __name__=='__main__':
    (ROOT/'shifts').mkdir(exist_ok=True,parents=True)
    jobs = enumerate(pd.read_csv(OUT/'vi.tsv',sep='\t').wav_path)
    with ProcessPoolExecutor(5) as pool:
        for i in pool.map(worker,jobs):
            if i%20==0:
                print(i,flush=True)
    v = load()
    print('Median pitch ratios', np.median(v['frames'][:,:,1]/v['frames'][:,:1,1],axis=0))
