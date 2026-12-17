"""Independently change harmonic spacing, envelope frequency scale and upper-band tilt."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product

import numpy as np
import pandas as pd
import pyworld
import soundfile as sf


from acoustic import OUT, DATA, FS, resample, features, reading, inventory

# One score per 1.8 s fragment. Same synthesis even for the unmodified controls.
def render(job):
    key, path = job
    x, fs = sf.read(path)
    x = resample(x, fs)
    # Centre on a high-energy passage rather than leading silence.
    n = int(FS*1.8)
    block = (x[:len(x)//320*320].reshape(-1,320)**2).mean(axis=1)
    start = int(np.argmax(np.convolve(block,np.ones(n//320),"valid")))*320
    x = np.ascontiguousarray(x[start:start+n])
    f0,t = pyworld.dio(x, FS, f0_floor=70, f0_ceil=500)
    f0 = pyworld.stonemask(x,f0,t,FS)
    spec = pyworld.cheaptrick(x,f0,t,FS,f0_floor=70)
    ap = pyworld.d4c(x,f0,t,FS,fft_size=2*(spec.shape[1]-1))
    freq = np.linspace(0,FS/2,spec.shape[1])
    shelf = np.clip(np.log2(np.maximum(freq,700)/700)/2,0,1)
    rows = []
    for size in [.84,1.,1.19]:
        # Warp the envelope while leaving the excitation and noise parameters separate.
        index = np.minimum(np.arange(len(freq))/size, len(freq)-1)
        lo = index.astype(int)
        frac = index-lo
        warped = spec[:,lo]*(1-frac)+spec[:,np.minimum(lo+1,len(freq)-1)]*frac
        for shift, tilt in product([-9,0,9],[-8,0,8]):
            pitch = np.where(f0>0,np.clip(f0*2**(shift/12),65,500),0)
            y = pyworld.synthesize(pitch,np.ascontiguousarray(warped*10**(tilt*shelf/10)),ap,FS)
            rows.append(dict(person=int(key[-3:]), size=size, semitones=shift, tilt=tilt,
                             actual=np.median(pitch[pitch>0]), **features(y,FS)))
    return rows


if __name__ == "__main__":
    d = reading(inventory())
    refs = d[(d.text_id=="rainbow_01") & (d["style"]=="regular")]
    with ProcessPoolExecutor(7) as ex:
        rows = list(ex.map(render,[(r.speaker_uid,DATA/r.audio_path) for r in refs.itertuples()]))
    df = pd.DataFrame([row for batch in rows for row in batch])
    print("Synthesis rows", len(df), "usable", df.hz.count())
    df.to_csv(OUT/"swings.csv",index=False)
