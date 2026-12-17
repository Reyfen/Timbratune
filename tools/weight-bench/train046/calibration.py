"""Virtual microphone equalization with two seconds of speech or a simulated playback probe."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import time
import numpy as np
import pandas as pd
from scipy import signal
import soundfile as sf
from channels import measure,normalize
from acoustic import resample
from confidence_noise import seed
from grid import ROOT,BANDS,save,population
from prepare45 import manifest
from train043.controls import jobs,source

DIR = ROOT/'calibration'
RATE = 44100
FREQ = np.array([0,95,160,250,400,630,1000,1600,2500,4000,6300,10000,22050])
MIC = np.array([[-10,-10,-6,-2,1,1,-1,0,3,6,6,1,-10],
                [4,5,6,4,0,-1,-1,1,-1,-6,-10,-10,-12],
                [-2,-1,-1,-2,3,4,1,-1,-3,2,4,0,-6],
                [-4,-3,0,-1,-1,-1,0,0,0,-1,-1,-2,-6]],float)
SPEAKER = np.array([-34,-30,-24,-14,-6,0,1,-2,4,1,-2,-5,-20.])
SETTINGS = ['skip','flat_probe','unknown_speaker','restricted','profiled','speech_prefix']


def color(x,curve):
    filt = signal.firwin2(2049,FREQ,10**(curve/20.),fs=RATE)
    return signal.fftconvolve(x,filt,mode='same')


def spectrum(x):
    f,w = signal.welch(x,RATE,nperseg=4096,noverlap=3072)
    bands = [10*np.log10(1.e-14+w[(f>=v*.80)&(f<=v*1.25)].mean()) for v in FREQ[1:-1]]
    curve = np.r_[bands[0],bands,bands[-1]]
    return curve-curve[5:9].mean()


def recordings(x,key,ref):
    rng = np.random.default_rng(seed('channel_'+key))
    mic = MIC[seed('mic_'+key)%4]
    # The recording distance and room differ from the playback probe.
    near = rng.uniform(-2,9)/(1+(FREQ/280)**4)
    dry = color(x,mic+near)
    dry[373:] += .24*dry[:-373].copy()
    noise = rng.normal(size=len(dry))
    recorded = normalize(dry+.065*np.linalg.norm(dry)/np.linalg.norm(noise)*noise)
    yield recorded
    probe = rng.normal(size=RATE*2)
    def measured(speaker):
        v = color(color(probe,speaker),mic)
        v[710:] += .31*v[:-710].copy()
        return spectrum(v)-spectrum(probe)
    def apply(estimate,amount=1.):
        return normalize(color(recorded,(-estimate*amount).clip(-8,8)))
    yield apply(measured(np.zeros_like(mic)))
    observed = measured(SPEAKER)
    yield apply(observed)
    yield apply(observed,np.array([0,0,0,0,0,.2,.6,.6,.6,.6,.5,.25,0]))
    yield apply(observed-(SPEAKER-SPEAKER[5:9].mean()))
    # Diagnostic upper limit on convenience. The prefix overlaps the test clip
    # and thus cannot establish persistence across future attempts.
    yield apply(spectrum(recorded[:2*RATE])-ref,.40)


def worker(job):
    i,key,path,ref = job
    dest = DIR/f'{i}.npz'
    if not dest.exists():
        x,sr = sf.read(path)
        waves = list(recordings(resample(x,sr,44100),key,ref))
        measure(dest,key,SETTINGS,waves)
    return i


def run(workers):
    DIR.mkdir(parents=True,exist_ok=True)
    ref = np.median([spectrum(source(paths[0])) for _,paths in jobs()],0)
    df = manifest().query("name=='libri'")
    start = time.monotonic()
    with ProcessPoolExecutor(workers) as pool:
        for i in pool.map(worker,[(r.i,r.key,r.path,ref) for r in df.itertuples()]):
            if i%10==0 or i==len(df)-1:
                print(i+1,round(time.monotonic()-start,1),flush=True)


def assess():
    import torch
    from common import speech,kernel,weights,ridge
    from networks import fit
    from classical import masks
    torch.set_num_threads(1)
    f,y,_,long,_ = speech()
    rows = []
    for row in population('weight').itertuples():
        with np.load(DIR/f'{row.i}.npz') as raw:
            assert raw['key']==row.key and list(raw['conditions'])==SETTINGS
            rows.append({k:raw[k] for k in ['v032','v040','x','reduced']})
    data = {k:np.vstack([v[k] for v in rows]) for k in rows[0]}
    n = len(SETTINGS)
    a = np.vstack([f['acoustic'],data['x']])
    scores = {'032':data['v032'],'040':data['v040']}
    scores['044_cpu'] = np.zeros(len(y)*n)
    for rep in range(10):
        group = np.load(ROOT/f'fusion/{rep}.npz')['group']
        tr = masks(group)
        _,p = fit(f['reduced'],y.repeat(2),long.repeat(2),tr,'cpu',extra=data['reduced'])
        for k in range(5):
            train = np.flatnonzero(tr[k])
            test = np.flatnonzero((group[::2]==k).repeat(n))
            assert not np.intersect1d(train//2,test//n).size
            gram = sum(kernel(x,train) for x in [a[:,:22],a[:,22:182],a[:,182:]])/3
            w = weights(y[train//2],long[train//2])
            v = ridge(gram,train,test+260,y[train//2],w)[:,0]
            scores['044_cpu'][test] += (1+3*(p[k,test]+v))*.1
    raw = np.load(ROOT/'channel-scores.npz')
    save(ROOT/'calibration.npz',**scores)
    rows = []
    truth = 1+6*y
    zone = np.digitize(truth,BANDS)
    for name,p in scores.items():
        current = name=='044_cpu'
        v = np.column_stack([raw['prior' if current else name][:,0],p.reshape(len(y),-1)])
        labels = np.digitize(v,BANDS if current else [10,12.5])
        if not current:
            labels[(v<0)|(v>=20)|~np.isfinite(v)] = -1
        for j,key in enumerate(['original',*SETTINGS]):
            ok = labels[:,j]==zone
            old = labels[:,1]==zone
            rows.append(dict(method=name,setting=key,correct=ok.sum(),long=ok[long].sum(),
                             light=ok[zone==0].sum(),false_light=((labels[:,j]==0)&(zone!=0)).sum(),
                             changed=(labels[:,0]!=labels[:,j]).sum(),improved=(ok&~old).sum(),
                             worse=(old&~ok).sum(),mae=abs(v[:,j]-truth).mean() if current else np.nan))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/'calibration.csv',index=False)
    print(result.round(3).to_string(index=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=2)
    args = parser.parse_args()
    run(args.workers)
    assess()
