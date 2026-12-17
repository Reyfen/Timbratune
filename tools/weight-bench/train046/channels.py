"""Run an extended microphone ladder on the same speech, including untouched channel types."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import numpy as np
import pandas as pd
from scipy import signal
import soundfile as sf
from grid import OUT,ROOT,save
from acoustic import resample
from confidence_noise import degrade,seed
from prepare45 import manifest
from source_features import simplify
from train043.controls import color,prepare,extract,session

NAMES = ['original','medium','mild','strong','close','pops','clipping','headset','room','auto_gain']
DIR = ROOT/'channels'
CAM = None


def normalize(v):
    return v / max(1.,abs(v).max()/.93)


def paths(x,key):
    yield x
    for level in ['medium','mild','strong']:
        yield degrade(x,level,seed(key)%4,key,key)
    close = color(x,[0,100,220,500,22050],[10,10,6,0,0])
    yield normalize(close)
    rng = np.random.default_rng(seed('pops_'+key))
    p = x.copy()
    # Add short low-frequency air bursts. Natural plosives can behave differently.
    length = int(44100*.075)
    for position in np.linspace(.10,.90,max(2,round(len(x)/44100*.65))):
        i = int(position*(len(x)-length))
        z = signal.sosfilt(signal.butter(4,170,fs=44100,output='sos'),rng.normal(size=length))
        z *= np.hanning(length)
        p[i:i+length] += z/abs(z).max()*abs(x).max()*1.6
    yield normalize(p)
    # Exact same percent of clipped samples on each take.
    yield np.clip(x/max(1.e-6,np.quantile(abs(x),.98)),-1.,1.)*.93
    headset = signal.sosfilt(signal.butter(4,[270,4150],fs=44100,btype='bandpass',output='sos'),x)
    yield normalize(headset)
    tail = rng.normal(size=17640)*np.exp(-np.arange(17640)/2300)
    tail[:300] = 0.
    tail *= .55/np.linalg.norm(tail)
    tail[0] = 1.
    yield normalize(signal.fftconvolve(x,tail)[:len(x)])
    # Time-dependent gain with a short lookahead. No training channel uses this compressor.
    level = np.sqrt(signal.lfilter([.001],[1,-.999],close**2)+1.e-8)
    yield normalize(close*(np.sqrt(np.mean(close**2))/level).clip(.15,6.)**.72)


def summarize(data):
    # Same recording-level summary as 0.4.3, retaining the probe's auxiliary inputs.
    m = data['mel'].astype('f2').astype('f')
    m = m[m.mean(1)>=np.quantile(m.mean(1),.25)]
    m -= m.mean(1,keepdims=True)
    lengths = np.minimum(96,len(data['mel'])-96*np.arange(len(data['aux'])))
    a = np.average(data['aux'],axis=0,weights=lengths).astype('f')
    a[0] = np.log2(max(a[0],40))
    return np.r_[a,m.mean(0),m.std(0),data['cam']]


def capture(job):
    i,key,path = job
    dest = DIR/f'{i}.npz'
    if dest.exists():
        return i
    v,sr = sf.read(path)
    waves = list(paths(resample(v,sr,44100),key))
    measure(dest,key,NAMES,waves)
    return i


def measure(dest,key,names,waves):
    global CAM
    if CAM is None:
        CAM = session()
    assert len(waves)==len(names)
    features = []
    with TemporaryDirectory(dir=dest.parent) as tmp:
        tmp = Path(tmp)
        for label,x in zip(names,waves):
            x.astype('<f8').tofile(tmp/(label+'.pcm'))
        for version in ('032','040'):
            dll = OUT/version/'probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll'
            (tmp/version).mkdir()
            subprocess.run(['dotnet',str(dll),str(tmp),str(tmp/version)],cwd=dll.parent,check=True)
        prepare.DEST = tmp
        for label,x in zip(names,waves):
            old = pd.read_csv(tmp/'032'/(label+'.csv'))
            rows = pd.read_csv(tmp/'040'/(label+'.csv'))
            y = resample(x,44100)
            prepare.feature(label,x,extract(y,CAM),rows)
            with np.load(tmp/(label+'.npz')) as feats:
                z = summarize(feats)
            reduced = simplify(np.ascontiguousarray(y,float))['reduced']
            assert len(z)==374 and np.isfinite(z).all()
            features.append(dict(x=z,reduced=reduced,v032=old.legacy.mean(),v040=rows.legacy.mean()))
    save(dest,key=key,conditions=np.array(names),**{k:np.stack([v[k] for v in features]) for k in features[0]})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=2)
    args = parser.parse_args()
    DIR.mkdir(exist_ok=True,parents=True)
    df = manifest().query("name=='libri'")
    start = time.monotonic()
    with ProcessPoolExecutor(args.workers) as pool:
        for i in pool.map(capture,[(r.i,r.key,r.path) for r in df.itertuples()]):
            print(i+1,len(df),round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    main()
