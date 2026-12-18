"""Diagnostic pitch intervention with a matched analysis/synthesis control on each microphone."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from time import monotonic
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
import pandas as pd
import soundfile as sf
from disagree049 import ROOT,sample,paths,diff,DEST
from freeze import verify

CACHE = ROOT/'resynthesis'
LABELS = ['roundtrip','half','centered']


def task(keys):
    from channels import measure,resample
    from light_intervene46 import prepared,render,FS
    from source47 import source
    from pulse49 import features
    waves = []
    for key in keys:
        if key.startswith('dev-'):
            from frames49 import libri
            _,channel,wav = key.split('-',2)
            signal = libri(wav)[int(channel)]
        else:
            v,sr = sf.read(DEST/'vctk'/(key+'.flac'))
            signal = resample(v,sr,44100)
        x = np.ascontiguousarray(resample(signal,44100),dtype=float)
        f,sp,ap = prepared(x)
        ratio = 160/np.median(f[f>0])
        for amount in [0.,.5,1.]:
            # Preserve the log pitch contour. Each file uses its own voiced median.
            u = render(x,'world',(f*ratio**amount,sp,ap))
            waves.append(resample(u,FS,44100))
    with TemporaryDirectory(dir=CACHE) as folder:
        path = Path(folder)/'inputs.npz'
        measure(path,'pitch',[f'edit{j}' for j in range(len(waves))],waves)
        with np.load(path) as z:
            a,h,old = z['x'],z['reduced'],z['v032']
    signals = [np.ascontiguousarray(resample(w,44100),dtype=float) for w in waves]
    s = np.stack([source(w)['vals'] for w in signals])
    pulse = np.stack([features(w) for w in signals])
    for j,key in enumerate(keys):
        sl = slice(3*j,3*j+3)
        dest = CACHE/(key+'.npz')
        with dest.with_suffix('.tmp').open('wb') as file:
            np.savez(file,x=np.c_[a,h,s][sl],old=old[sl],pulse=pulse[sl],seconds=len(waves[3*j])/44100)
        dest.with_suffix('.tmp').replace(dest)


def main():
    a,f,ids = sample()
    t = pd.read_csv(ROOT/'pairs.csv')
    x,y = [v.loc[ids] for v in paths(f,'023')]
    keys = list(x.id)+list(y.id)
    CACHE.mkdir(exist_ok=True)
    render_all(keys)
    summarize(t,x,y,ids,keys)


def render_all(keys):
    jobs = [k for k in keys if not (CACHE/(k+'.npz')).exists()]
    print(len(jobs),'recordings for pitch intervention',flush=True)
    start = monotonic()
    if jobs:
        with ProcessPoolExecutor(5) as pool:
            tasks = [pool.submit(task,jobs[j:j+4]) for j in range(0,len(jobs),4)]
            for j,future in enumerate(as_completed(tasks)):
                future.result()
                if (j+1)%5==0:
                    print(j+1,len(tasks),round(monotonic()-start,1),flush=True)


def summarize(t,x,y,ids,keys):
    from time49 import predict,read
    from replay49 import evaluate
    u = [read(CACHE/(key+'.npz')) for key in keys]
    z = np.vstack([v['x'] for v in u]).astype(float)
    pulse = np.vstack([v['pulse'] for v in u])
    seconds = np.repeat([v['seconds'] for v in u],3)
    p = evaluate(predict(z),pulse,z[:,0],seconds)[:,-1]
    cols = ['adjusted','legacy','st']
    values = np.c_[p,np.concatenate([v['old'] for v in u]),12*z[:,0]].reshape(2,len(ids),3,3)
    np.savez(ROOT/'pitch-inputs.npz',id=np.array(ids,dtype=str),scores=values)
    results = []
    for j,run in enumerate(['original',*LABELS]):
        data = [v[cols] for v in (x,y)] if j==0 else [pd.DataFrame(q[:,j-1],index=ids,columns=cols) for q in values]
        d,e = [diff(t,v,cols) for v in data]
        for k in cols[:2]:
            t[run+'_'+k+'_mic1'] = d[k]
            t[run+'_'+k+'_mic2'] = e[k]
            hit = (d[k]>0)&(e[k]>0)
            op = t.pitch_group=='opposed'
            w = t.legacy_only
            results.append(dict(path=run,model=k,mic1=(d[k]>0).sum(),mic2=(e[k]>0).sum(),
                                both=hit.sum(),flips=(d[k]*e[k]<0).sum(),opposed=hit[op].sum(),
                                win94=hit[w].sum(),op28=hit[w&op].sum(),op10=hit[t.repeat_win&op].sum(),
                                gap=abs(data[0][k]-data[1][k]).mean(),contrast=abs(d[k]).mean(),
                                opposed_margin=d[k][w&op].mean(),op28_pitch=d.st[w&op].mean(),
                                op28_pitch_abs=abs(d.st[w&op]).mean()))
    out = pd.DataFrame(results)
    out.to_csv(ROOT/'pitch.csv',index=False)
    t.to_csv(ROOT/'interventions.csv',index=False)
    print(out.round(3).to_string(index=False))


if __name__=='__main__':
    verify()
    main()
