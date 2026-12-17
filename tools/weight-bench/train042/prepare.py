"""Build the offline training inputs on the research PC. Never run on the satellite."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from tempfile import TemporaryDirectory
import sys
import subprocess
import numpy as np
import pandas as pd
import soundfile as sf
from acoustic import OUT, FS, resample
from confidence_noise import degrade, seed
from songs import clips
from timbre_features import BANK, extract, session

DEST=OUT/'kit-build/features'
DLL=OUT/'040/probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll'
LENGTH=12*FS
HOP=FS//8


def spectrogram(x):
    # Eight 125 ms bins per second. Average spectra on all the 10 ms frames
    # inside each bin. No audio or individual rater responses enter the kit.
    win=np.hanning(400)**.85
    chunks=[]
    for start in range(0,len(x),LENGTH):
        part=x[start:start+LENGTH]
        if len(part)<400:
            part=np.pad(part,(0,400-len(part)))
        a=np.lib.stride_tricks.sliding_window_view(part,400)[::160]
        a=a-a.mean(axis=1,keepdims=True)
        a-=.97*np.column_stack([a[:,0],a[:,:-1]])
        power=abs(np.fft.rfft(a*win,n=512))**2
        logmel=np.log(np.maximum(power@BANK,1.e-7))
        group=(160*np.arange(len(a))+200)//HOP
        means=np.add.reduceat(logmel,np.r_[0,np.flatnonzero(np.diff(group))+1])
        chunks.append(means/np.bincount(group)[:,None])
    result=np.vstack(chunks)
    result-=np.quantile(result.mean(1),.85)
    return result.astype('f')


def feature(name,x,cam,rows):
    y=resample(x,44100)
    mel=spectrogram(y)
    # Summaries from actual 0.4.0 selected frames. Preserve separate harmonics.
    cols=['f0','f1','f2','f3','b1','b2','b3','k3','legacy']
    m=rows[cols].to_numpy()
    m=np.c_[m,rows.h1-rows.a3]
    aux=[]
    for i in range((len(mel)+95)//96):
        keep=np.floor(rows.time.to_numpy()/12).astype(int)==i
        u=m[keep] if keep.any() else m
        if not len(u):
            raise ValueError(f"No 0.4.0 measurements in {name}")
        q=np.nanpercentile(u,[25,50,75],axis=0)
        aux.append(np.r_[q[1],q[2]-q[0],keep.sum()/len(m),rows.legacy.mean()])
    aux=np.array(aux,dtype='f')
    assert all(np.isfinite(v).all() for v in [mel,cam,aux])
    np.savez(DEST/(name+'.npz'),mel=mel,cam=cam[:192].astype('f'),aux=aux,
             seconds=len(x)/44100,legacy=rows.legacy.mean())


def group(number):
    # Run the pinned engine once per recording and condition. Temp PCM deleted on exit.
    if number>0:
        gen=((r['rec_id'],x) for r,x in clips(number))
        with np.load(OUT/f'repr_songs_{number}.npz') as f:
            cams={k:f[k] for k in f.files}
    elif number==0:
        def readings():
            for p in sorted((OUT/'libri').glob('*.wav')):
                x,rate=sf.read(p)
                yield p.stem,resample(x,rate,44100)
        gen=readings()
        cams={}
        for tag,key in [('reading',''),('noisy_vi','_medium')]:
            with np.load(OUT/f'repr_{tag}.npz') as f:
                cams.update({k+key:f[k] for k in f.files})
    else:
        reg=session()
        for p in sorted((OUT/'inputs').glob('*.pcm')):
            if (DEST/(p.stem+'.npz')).exists():
                continue
            x=np.memmap(p,'<f8','r')
            feature(p.stem,x,extract(resample(x,44100),reg),pd.read_csv(OUT/'040/rows'/(p.stem+'.csv')))
        print("TT features ready",flush=True)
        return
    for ix,(key,x) in enumerate(gen):
        if all((DEST/(key+s+'.npz')).exists() for s in ('','_medium')):
            continue
        path=(int(key.split('_')[0][2:]) if number else seed(key))%4
        pair={key:x,key+'_medium':degrade(x,'medium',path,key,key)}
        with TemporaryDirectory(dir=DEST) as tmp:
            for k,v in pair.items():
                v.astype('<f8').tofile(Path(tmp)/(k+'.pcm'))
            subprocess.run(['dotnet',str(DLL),tmp,tmp],cwd=DLL.parent,check=True)
            for k,v in pair.items():
                feature(k,v,cams[k],pd.read_csv(Path(tmp)/(k+'.csv')))
        if ix%5==0:
            print("source",number,"pair",ix+1,flush=True)
    print("done",number,flush=True)


if __name__=="__main__":
    DEST.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(group,range(-1,7)))
