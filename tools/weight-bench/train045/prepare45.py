"""Audio-only features and independent targets, all external to the user's recordings."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import argparse
import time

import numpy as np
import pandas as pd
from scipy.signal import find_peaks
import soundfile as sf
from source_features import track, simplify, summarize, tract, FS
from common import OUT
from acoustic import DATA, inventory, resample
from confidence_noise import degrade, seed
from timbre_features import BANK
from train043.controls import jobs, controls, CASES

ROOT = OUT/'weight045'
TARGETS = ['weight','size','impression','breath','contact']


def signal_features(x):
    v = np.ascontiguousarray(resample(x,44100),dtype=float)
    f,t = track(v)
    # Pool spectral statistics independently of pitch tracking. Keep breathy
    # or irregular recordings in the evaluation even if simple periodicity fails.
    z = np.lib.stride_tricks.sliding_window_view(v,400)[::160].copy()
    z -= z.mean(1,keepdims=True)
    spec = abs(np.fft.rfft(z*np.hanning(400),n=512))**2
    energy = spec.sum(1)
    active = energy > max(1.e-16,np.quantile(energy,.95)*.005)
    if active.sum()<5:
        raise ValueError('Too little audio')
    mel = 10*np.log10(spec[active] @ BANK+1.e-14)
    mel -= mel.mean(1,keepdims=True)
    p = spec[active,3:160]
    flat = np.exp(np.log(p+1.e-15).mean(1))/(p.mean(1)+1.e-15)
    pitch = f[f>0]
    voiced = len(pitch)/len(f)
    pitch_ref = np.median(pitch) if len(pitch) else 160.
    try:
        h = simplify(v,(f,t))
    except ValueError:
        h = {key:np.zeros(36) for key in ['raw','reduced','envelope']}
        h['detail'] = np.zeros(27)
        h['frames'] = np.array([0,pitch_ref,0])
    # LP resonances on high-energy voiced frames. No supplied formant tracks
    # enter the inputs. Windowed peak search is a deliberately simple comparator.
    valid = np.flatnonzero((f>=70)&(f<=600)&(t>.026)&(t<len(v)/FS-.026))
    if not len(valid):
        valid = np.flatnonzero((t>.026)&(t<len(v)/FS-.026))
    ids = valid[np.linspace(0,len(valid)-1,min(len(valid),150)).astype(int)]
    frame = v[np.rint(t[ids,None]*FS).astype(int)+np.arange(-400,400)]
    frame -= frame.mean(1,keepdims=True)
    a = tract(frame,np.maximum(f[ids],70))
    response = -20*np.log10(np.maximum(abs(np.fft.rfft(a,1024)),1.e-6))
    freq = np.fft.rfftfreq(1024,1/FS)
    peaks = []
    for row in response:
        ix = find_peaks(row,prominence=.7,distance=14)[0]
        hz = freq[ix]
        candidate = hz[(hz>160)&(hz<5100)]
        if len(candidate)>=4 and 800<candidate[1]<2650 and 1600<candidate[2]<3900:
            peaks.append(candidate[:4])
    if not peaks:
        peaks = [[500.,1500.,2500.,3500.]]
    peaks = np.asarray(peaks)
    s = np.mean(np.log([1500,2500,3500]/np.median(peaks[:,1:],axis=0)))
    # Corrected H1-H2 and harmonic vs interharmonic energy are separate cues.
    shape = h['detail']
    ratio = shape[5:9].mean()
    return dict(raw=h['raw'],reduced=h['reduced'],detail=shape,envelope=h['envelope'],
                pitch=np.array([np.log2(h['frames'][1]),h['frames'][2],voiced]),
                resonances=summarize(peaks),mel=np.r_[mel.mean(0),mel.std(0)],
                noise=np.r_[np.quantile(flat,[.25,.5,.75]),np.quantile(np.log(energy[active]),[.9])-
                            np.quantile(np.log(energy[active]),[.2]),float(h['frames'][0]>0)],
                dsp=np.array([-shape[1],s,-np.log2(h['frames'][1]/160.)+s,-ratio,-shape[1]]))


def worker(task):
    name,index,key,path = task
    out = ROOT/name
    out.mkdir(exist_ok=True,parents=True)
    dest = out/f'{index}.npz'
    if dest.exists():
        return name
    if name=='ears':
        z = [signal_features(x/max(1.,abs(x).max()/.93)) for _,x in controls(index,path)]
    else:
        x,sr = sf.read(path)
        assert x.ndim==1
        x = resample(x,sr,44100)
        z = [signal_features(x),signal_features(degrade(x,'medium',seed(key)%4,key,key))]
    temp = dest.with_suffix('.tmp')
    with temp.open('wb') as file:
        np.savez(file,rec=key,**{k:np.stack([v[k] for v in z]) for k in z[0]})
    temp.replace(dest)
    return name


def manifest():
    df = inventory().set_index('rec_id')
    a = pd.read_csv(OUT/'vi.tsv',sep='\t')
    votes = lambda k:a[k].str.split('-',expand=True).astype(float).mean(1)
    rows = []
    for i,p in enumerate(a.wav_path):
        key = Path(p).stem
        rows.append(dict(name='libri',i=i,key=key,speaker=key.split('_')[0],
                         path=str(OUT/'libri'/Path(p).name),weight=8.-votes('thick-thin')[i],
                         impression=8.-votes('m-f')[i]))
    scores = pd.read_csv(DATA/'labels/ratings.csv')
    b = scores[scores.scale=='cape_v_breathiness'].groupby(['rec_id','rater']).value.mean().groupby('rec_id').mean()
    tr = pd.read_csv(DATA/'labels/formants_tracks.csv')
    # A size proxy in log units, derived from independently annotated F2-F4.
    freq = tr.groupby('rec_id')[['F2','F3','F4']].median()
    size = pd.Series(np.log([1500,2500,3500]/freq.to_numpy()).mean(1),index=freq.index)
    contact = pd.read_csv(OUT/'contact_quality.csv').groupby('key').c35.mean()
    for name,target,series in [('pvqd','breath',b),('vtr','size',size),('ptdb','contact',contact)]:
        for i,(key,value) in enumerate(series.items()):
            v = df.loc[key]
            assert v.source==name
            rows.append(dict(name=name,i=i,key=key,speaker=v.speaker_uid,path=str(DATA/v.audio_path),
                             **{target:value}))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=5)
    args = parser.parse_args()
    start = time.monotonic()
    ROOT.mkdir(exist_ok=True,parents=True)
    m = manifest()
    m.drop(columns='path').to_csv(ROOT/'manifest.csv',index=False)
    work = [(r.name,r.i,r.key,r.path) for r in m.itertuples()]
    work.extend(('ears',i,str(i),p) for i,p in jobs())
    with ProcessPoolExecutor(args.workers) as pool:
        for i,name in enumerate(pool.map(worker,work),1):
            if i%100==0 or i==len(work):
                print(name,i,len(work),'elapsed',round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    main()
