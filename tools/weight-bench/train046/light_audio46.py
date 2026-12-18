"""Independent, time-resolved acoustic measurements for the fixed light-voice audit."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import time
import numpy as np
import pandas as pd
from scipy.signal import find_peaks
import soundfile as sf
from source_features import track,tract,FS,simplify
from grid import save,OUT,ROOT,population
from acoustic import resample
from confidence_noise import degrade,seed
from matrix46 import DEST
from audio46 import db,center,harmonic,correction,frames

CACHE = DEST/'spectra'
FIELDS = ['time','f0','level','periodicity','jump','f1','f2','f3','h12','corrected12','tilt','low_high',
          'interharmonic','hf_ratio','h1a3','sharp','rms','stable','f0_motion','cpp','h1rel']


def waves(i):
    key = population('weight').key.iloc[i]
    x,sr = sf.read(OUT/'libri'/(key+'.wav'))
    assert x.ndim==1
    v = resample(x,sr,44100)
    for y in [v,degrade(v,'medium',seed(key)%4,key,key)]:
        yield np.ascontiguousarray(resample(y,44100),dtype=float)


def resonance(poly):
    hz = np.fft.rfftfreq(1024,1/FS)
    env = -db(abs(np.fft.rfft(poly,1024)))
    pos = np.full((len(env),3),np.nan)
    for i,row in enumerate(env):
        j = find_peaks(row,prominence=.7,distance=14)[0]
        v = hz[j]
        ok = v[(v>160)&(v<5100)]
        if len(ok)>=3 and ok[0]<1150 and 750<ok[1]<2950 and 1600<ok[2]<4050:
            pos[i] = ok[:3]
    return pos


def measure(x):
    f,t = track(x)
    p = frames(x,(f,t))
    hz = p['hz']
    a = p['a']
    periodic = p['periodicity']
    onset = db(np.linalg.norm(a[:,400:],axis=1))-db(np.linalg.norm(a[:,:400],axis=1))
    level = p['level'][0]
    motion = abs(12*np.log2(np.maximum(1,np.interp(p['t']+.02,t,f))/
                            np.maximum(1,np.interp(p['t']-.02,t,f))))
    stable = (abs(onset)<7)&(periodic>.62)&(level>np.percentile(level,95)-22)&(motion<1.5)
    assert stable.sum()>=2
    pos = resonance(tract(a,hz))
    peak,noise = harmonic(x,p,6)
    H = db(peak)
    h = H+correction(p)
    k = np.log2(np.arange(1,13))
    tilt = center(h)@center(k)/np.sum(center(k)**2)
    power = abs(np.fft.rfft(a*np.hanning(800),n=2048))**2
    freq = np.fft.rfftfreq(2048,1/FS)
    spectral = np.sqrt(power)
    ratio = db(np.sqrt(power[:,(freq>=2000)&(freq<5000)].sum(1)))-db(np.sqrt(power[:,(freq>=100)&(freq<2000)].sum(1)))
    # Raw contrast to the strongest bin near a candidate F3. No claim of a textbook corrected A3.
    a3 = np.max(np.where(abs(freq[None]-pos[:,2:3])<200,spectral,0),1)
    h1 = np.max(np.where(abs(freq[None]-hz[:,None])<35,spectral,0),1)
    h1a3 = np.where(np.isfinite(pos[:,2]),db(h1)-db(a3),np.nan)
    # A local cepstral contrast (not clinical CPPS).
    cep = np.fft.irfft(np.log(np.maximum(spectral,1.e-10)))
    q = np.arange(25,250)
    use = abs(q[None]-FS/hz[:,None])<.15*FS/hz[:,None]
    cpp = np.max(np.where(use,cep[:,q],-np.inf),1)-np.median(cep[:,q],1)
    sharp = (power[:,:640]@freq[:640])/power[:,:640].sum(1)
    values = np.c_[p['t'],hz,level-np.percentile(level,95),periodic,onset,pos,
                   H[:,0]-H[:,1],h[:,0]-h[:,1],tilt,h[:,:2].mean(1)-h[:,4:8].mean(1),
                   (db(noise)-H).mean(1),ratio,h1a3,sharp,level,stable,motion,cpp,
                   db(h1*2/np.hanning(800).sum())-level]
    assert values.shape[1]==len(FIELDS)
    # Spectra relative to each frame's largest bin. Store only numerical measurements.
    spec = db(spectral[:,:641])
    return dict(seconds=len(x)/FS,features=values,raw=center(H),adjusted=center(h),
                spectrum=spec-spec.max(1,keepdims=True),support=stable,rate=len(hz),
                voiced=np.mean(f>0),f0_all=np.median(f[f>0]),level_all=db(np.sqrt(np.mean(x*x))))


def extract(i):
    key = population('weight').key.iloc[i]
    for j,x in enumerate(waves(i)):
        dest = CACHE/f'{i}-{j}.npz'
        if dest.exists():
            with np.load(dest) as prev:
                if prev['features'].shape[1]==len(FIELDS):
                    continue
        with np.load(ROOT/f'channels/{i}.npz') as raw:
            assert raw['key'].item()==key
            np.testing.assert_allclose(simplify(x)['reduced'],raw['reduced'][j],atol=.00002)
        save(dest,key=key,**measure(x))
    return i


def read(i,j):
    with np.load(CACHE/f'{i}-{j}.npz') as raw:
        return {k:raw[k] for k in raw.files}


def run():
    CACHE.mkdir(parents=True,exist_ok=True)
    t = time.monotonic()
    with ProcessPoolExecutor(4) as pool:
        for i in pool.map(extract,range(130)):
            if (i+1)%10==0 or i==0:
                print(i+1,round(time.monotonic()-t,1),flush=True)


if __name__=='__main__':
    run()
