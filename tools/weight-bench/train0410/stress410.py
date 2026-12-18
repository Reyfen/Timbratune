"""Paired counterfactuals. A stress test of dependence, never additional listener votes."""
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import pandas as pd
import soundfile as sf
from pitch410 import manipulate
from examples410 import score
from fetch410 import DEST
from frames49 import tt
from teachers_fetch import DIR
from teachers import STEPS
from acoustic import resample
from source_features import track
from relative410 import ROOT,cache,learn,predict,mix,design,development,data
from protect410 import infer,GUARD
from freeze import verify
from change410 import more

CACHE = ROOT/'stress'


def inputs(kind,j):
    if kind=='VVD':
        for word in ('hit','key'):
            for k in (2,3,5,6):
                v,sr = sf.read(DIR/f'{j+1:03d}'/STEPS[k]/(word+'.wav'),always_2d=True)
                yield resample(v.mean(1),sr,44100)
    if kind=='DSFD':
        for text in ['aa','sent_1','sent_2']:
            for setting in ['low-low-low','low-low-high']:
                v,sr = sf.read(DEST/setting/(text+'.wav'))
                assert sr==44100
                yield v
    if kind=='devices':
        yield from tt(j)


def job(item):
    kind,j = item
    path = CACHE/f'{kind}-{j}.npz'
    if path.exists():
        return
    waves = []
    for v in inputs(kind,j):
        waves.extend(manipulate(v,k) for k in [0,-3,3])
    ok = []
    for v in waves:
        f,_ = track(resample(v,44100))
        ok.append(((f>=70)&(f<=600)).any())
    z = score([v for v,use in zip(waves,ok) if use])
    out = {}
    for k,a in z.items():
        out[k] = np.full((len(waves),*a.shape[1:]),np.nan)
        out[k][ok] = a
    with path.with_suffix('.partial').open('wb') as f:
        np.savez(f,**out)
    path.with_suffix('.partial').replace(path)


def run():
    verify()
    CACHE.mkdir(exist_ok=True)
    tasks = [('VVD',j) for j in range(3)]+[('DSFD',0)]+[('devices',j) for j in range(6)]
    with ProcessPoolExecutor(4) as pool:
        for i,t in enumerate(as_completed([pool.submit(job,k) for k in tasks])):
            t.result()
            print(i+1,'of',len(tasks),flush=True)
    dev = development()
    controls = np.concatenate([dev['x'],dev['pulse']],axis=-1)
    teachers = design(data('teacher')).reshape(3,2,7,2,616)
    choice = (ROOT/'relative.txt').read_text(encoding='utf-8')
    results = {}
    for kind,j in tasks:
        d = cache(CACHE/f'{kind}-{j}.npz')
        p = infer(d)
        fit = learn(teachers[np.arange(3)!=j] if kind=='VVD' else teachers,controls)
        q = mix(p['adjusted'],predict(design(d),fit))[choice]
        for k,v in {'st':12*d['x'][:,0],'adjusted':p['adjusted'],'guard':p[GUARD],'relative':q,
                    **more(d,q,p['unguarded'],j if kind=='VVD' else -1)}.items():
            results.setdefault((kind,k),[]).append(v.reshape(-1,3))
    rows = []
    for (kind,key),a in results.items():
        x = np.stack(a)
        if kind=='devices':
            left,right = np.broadcast_arrays(x[None,:4],x[4:6,None])
        else:
            left,right = x[:,::2],x[:,1::2]
        for path,i,j in [('control',0,0),('against',1,2),('with',2,1)]:
            for index,delta in enumerate((right[...,j]-left[...,i]).ravel()):
                rows.append(dict(group=kind,model=key,pair=index,path=path,delta=delta))
    z = pd.DataFrame(rows).pivot(index=['group','pair','path'],columns='model',values='delta').reset_index()
    z.to_csv(ROOT/'stress.csv',index=False)
    print(z.groupby(['group','path']).agg({'st':'mean','adjusted':'count'}))


if __name__=='__main__':
    run()
