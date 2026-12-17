"""Align AVID's segmented microphone paragraphs to the stereo speech/EGG sessions."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import io
import re
import time
import zipfile

import numpy as np
import pandas as pd
from scipy import signal
import soundfile as sf
from grid import ROOT,save
from audio46 import frames,contact,weight,track
from voice_frames import contact as occupancy
from acoustic import resample
from confidence_noise import degrade,seed
from prepare45 import signal_features

DIR = ROOT/'avid'
SUFFIX = 'AVID/Repository 2/'
STEP = 441


def envelope(x):
    v = x[:len(x)//STEP*STEP].reshape(-1,STEP).astype('f')
    return np.sqrt(np.mean(v*v,axis=1))


def locate(reference,raw,env):
    # Coarsely locate using amplitude envelopes, refine and verify with signed
    # waveform correlation on both channels. Skip mismatches in the final audit.
    pattern = envelope(reference)
    pattern -= pattern.mean()
    n = len(pattern)
    candidates = []
    for channel,b in enumerate(env):
        sums = np.r_[0.,np.cumsum(b,dtype=float)]
        energy = np.r_[0.,np.cumsum(b*b,dtype=float)]
        var = (energy[n:]-energy[:-n])-(sums[n:]-sums[:-n])**2/n
        corr = signal.correlate(b,pattern,mode='valid',method='fft')
        ratio = corr/(np.sqrt(np.maximum(0,var))*np.linalg.norm(pattern)+1.e-6)
        start = int(ratio.argmax())*STEP
        a,end = max(start-3*STEP,0),min(start+3*STEP+len(reference),len(raw))
        chunk = raw[a:end,channel].astype('f')/32768
        if len(chunk)<len(reference):
            continue
        v = signal.correlate(chunk,reference.astype('f'),mode='valid',method='fft')
        loc = abs(v).argmax()
        signed = v[loc]/(np.linalg.norm(reference)*np.linalg.norm(chunk[loc:loc+len(reference)])+1.e-10)
        candidates.append((abs(signed),channel,a+int(loc),signed))
    return max(candidates,default=(0.,0,0,0.))


def extract(x,egg,key):
    v = resample(x,44100)
    hz,t = track(v)
    good,c35,c50,span,jump = occupancy(egg,44100,t,hz)
    good &= (t>.05)&(t<len(v)/16000.-.05)
    if good.sum()<30:
        return None
    data = {}
    for rate in [35,50]:
        a = c35 if rate==35 else c50
        data[f'c{rate}'] = np.mean(a[good])
    data.update(support=good.sum(),periodic=good.mean(),pitch=np.median(hz[good]))
    result = []
    for i,channel in enumerate([x,degrade(x,'medium',seed(key)%4,key,key)]):
        u = resample(channel,44100)
        p = frames(u,track(u) if i else (hz,t))
        h = signal_features(channel)
        result.append(dict(contact=contact(u,p)[0],weight=weight(u,p)[0],envelope=h['envelope'],
                           dsp=h['dsp'],detail=h['detail'],reduced=h['reduced'],noise=h['noise']))
    data.update({k:np.stack([r[k] for r in result]) for k in result[0]})
    return data


def worker(person):
    with zipfile.ZipFile(DIR/'AVID.zip') as archive:
        rawnames = [name for name in archive.namelist()
                     if re.fullmatch(r'AVID/Repository 1/Spk'+str(person)+r'_[0-9]+\.wav',name,re.I)]
        clips = [name for name in archive.namelist() if name.startswith(SUFFIX+'PARA/sp'+str(person)+'_')
                 and name.endswith('.wav')]
        assert len(clips)==16
        dest = DIR/'records'
        complete = []
        for name in clips:
            path = dest/(name.split('/')[-1]+'.npz')
            if not path.exists():
                continue
            with np.load(path) as old:
                if 'envelope' in old.files:
                    complete.append(name)
                    continue
                previous = {k:old[k] for k in old.files}
            # Add the omitted spectral envelope to earlier local caches. Check
            # that the corresponding reduced spectra match on both channels.
            key = previous['key'].item()
            x,sr = sf.read(io.BytesIO(archive.read(name)))
            assert sr==44100 and x.ndim==1
            pair = [signal_features(v) for v in [x,degrade(x,'medium',seed(key)%4,key,key)]]
            np.testing.assert_allclose(previous['reduced'],np.stack([r['reduced'] for r in pair]),atol=1.e-5)
            save(path,**previous,envelope=np.stack([r['envelope'] for r in pair]))
            complete.append(name)
        if len(complete)==len(clips):
            return person,len(clips),[]
        sources = []
        for rawname in rawnames:
            raw,sr = sf.read(io.BytesIO(archive.read(rawname)),dtype='int16')
            assert sr==44100 and raw.shape[1]==2
            sources.append((raw,[envelope(raw[:,j]) for j in range(2)]))
        quality = []
        for name in clips:
            key = name.split('/')[-1]
            path = dest/(key+'.npz')
            if path.exists():
                continue
            x,rate = sf.read(io.BytesIO(archive.read(name)))
            assert x.ndim==1 and rate==44100
            (score,mic,offset,sign),number = max((locate(x,a,e),j) for j,(a,e) in enumerate(sources))
            raw = sources[number][0]
            quality.append((round(float(score),3),mic))
            if score<.92:
                continue
            egg = raw[offset:offset+len(x),1-mic].astype(float)/32768
            z = extract(x,egg,key)
            if z is None:
                continue
            save(path,key=key,seconds=len(x)/rate,match=score,channel=mic,session=number,offset=offset,**z)
    return person,len(clips),quality


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=2)
    parser.add_argument('--limit',type=int,default=50)
    args = parser.parse_args()
    start = time.monotonic()
    with zipfile.ZipFile(DIR/'AVID.zip') as archive:
        (DIR/'Metadata_with_labels_PARA.csv').write_bytes(archive.read(SUFFIX+'Metadata_with_labels_PARA.csv'))
    with ProcessPoolExecutor(args.workers) as pool:
        for record in pool.map(worker,range(1,args.limit+1)):
            print(record,round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    main()
