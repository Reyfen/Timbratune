"""Keep waveform and harmonic views at voiced frames. No EGG input to feature generation."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import io
import re
import time
import zipfile

import numpy as np
from scipy import signal
import soundfile as sf
from grid import ROOT,PRIOR,save
from audio46 import center,db,frames,interpolate,track,tract,correction,FS
from confidence_noise import degrade,seed
from acoustic import resample,DATA
from prepare45 import manifest
from voice_frames import contact as occupancy
from avid import DIR,SUFFIX

FOLDER = ROOT/'pulses'


def transform(x,egg=None,rate=44100):
    u = np.ascontiguousarray(resample(x,44100),dtype=float)
    p = frames(u,track(u))
    # Keep a time-stratified sample. All feature views see exactly the same times.
    if len(p['hz'])>144:
        ix = np.linspace(0,len(p['hz'])-1,144).astype(int)
        for k in ['a','ix','hz','periodicity','t']:
            p[k] = p[k][ix]
    hz = p['hz']
    a = interpolate(u,p['ix'],hz,6)
    raw = a/(a.std(1,keepdims=True)+1.e-9)
    # Whiten in the time domain before pitch normalization.
    coeff = tract(p['a'],hz)
    win = u[p['ix'][:,None]+np.arange(-780,781)]
    hist = np.lib.stride_tricks.sliding_window_view(win,coeff.shape[1],axis=1)
    white = np.einsum('ijk,ik->ij',hist,coeff[:,::-1])
    pos = 780-coeff.shape[1]+1+np.arange(-192,192)*FS/(64*hz[:,None])
    j = np.floor(pos).astype(int)
    start = np.take_along_axis(white,j,1)
    residual = center(start+(pos-j)*(np.take_along_axis(white,j+1,1)-start))
    residual /= residual.std(1,keepdims=True)+1.e-9
    fft = np.fft.rfft(raw*np.hanning(384))
    k = 6*np.arange(1,13)
    peaks = fft[:,k]
    noise = np.abs(fft[:,k-3])
    h = center(db(np.abs(peaks)))
    inv = correction(p)
    # Relative phase suppresses arbitrary frame-start time.
    phase = np.angle(peaks)-np.angle(peaks[:,:1])*np.arange(1,13)
    contrast = (db(np.abs(peaks))-db(noise)).clip(-40,50)
    def moments(x):
        return np.c_[np.mean(x**3,1),np.mean(x**4,1),x.min(1),x.max(1),
                     np.diff(x,axis=1).std(1),np.abs(x).mean(1)]
    x1 = np.c_[h+inv,contrast,np.sin(phase),np.cos(phase),moments(raw),
               moments(residual),p['periodicity'],h,inv,np.log2(hz/160.)]
    wave = np.stack([raw,residual],1)
    labels = np.zeros((len(hz),3))
    if egg is not None:
        good,c35,c50,_,_ = occupancy(egg,rate,p['t'],hz)
        labels = np.c_[good,c35,c50]
    assert x1.shape[1]==86 and np.isfinite(x1).all() and np.isfinite(wave).all()
    return dict(tab=x1.astype('f'),wave=wave.astype('float16'),labels=labels.astype('f'))


def paths(x,key,egg=None,rate=44100):
    out = {}
    for mic,u in enumerate([x,degrade(x,'medium',seed(key)%4,key,key)]):
        for k,v in transform(u,egg,rate).items():
            out[k+str(mic)] = v
    return out


def avid_person(person):
    ready = sorted((DIR/'records').glob(f'sp{person}_*.npz'))
    if len(ready)<1:
        raise ValueError(f'No matched paragraphs for {person}')
    with zipfile.ZipFile(DIR/'AVID.zip') as archive:
        files = [n for n in archive.namelist()
                 if re.fullmatch(r'AVID/Repository 1/Spk'+str(person)+r'_[0-9]+\.wav',n,re.I)]
        raw = {}
        for file in ready:
            dest = FOLDER/'avid'/file.name
            if dest.exists():
                continue
            with np.load(file) as data:
                key = data['key'].item()
                channel,offset,idx = [int(data[k]) for k in ['channel','offset','session']]
                out = {k:data[k] for k in ['c35','c50','pitch','seconds']}
            if idx not in raw:
                raw[idx],sr = sf.read(io.BytesIO(archive.read(files[idx])),dtype='int16')
                assert sr==44100
            x,rate = sf.read(io.BytesIO(archive.read(SUFFIX+'PARA/'+key)))
            assert rate==44100
            egg = raw[idx][offset:offset+len(x),1-channel].astype(float)/32768
            save(dest,key=key,person=person,**out,**paths(x,key,egg))
    return person


def corpus(job):
    name,index,key,path,who = job
    dest = FOLDER/name/f'{index}.npz'
    if dest.exists():
        return key
    x,sr = sf.read(path)
    if name=='ptdb':
        egg,rate = sf.read(path.with_suffix('.lar.wav'))
    else:
        egg,rate = None,44100
    save(dest,key=key,person=who,**paths(resample(x,sr,44100),key,egg,rate))
    return key


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=2)
    parser.add_argument('--corpus',action='store_true')
    parser.add_argument('--first',type=int,default=1)
    parser.add_argument('--last',type=int,default=50)
    args = parser.parse_args()
    start = time.monotonic()
    with ProcessPoolExecutor(args.workers) as pool:
        if args.corpus:
            df = manifest()
            jobs = [(r.name,r.i,r.key,DATA/r.path,r.speaker)
                    for r in df.itertuples() if r.name in ['ptdb','libri']]
            for i,k in enumerate(pool.map(corpus,jobs,chunksize=3),1):
                if i%50==0 or i==len(jobs):
                    print(k,i,len(jobs),round(time.monotonic()-start,1),flush=True)
        else:
            for who in pool.map(avid_person,range(args.first,args.last+1)):
                print(who,round(time.monotonic()-start,1),flush=True)
