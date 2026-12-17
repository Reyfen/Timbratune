"""Separate vocoder effects from pitch contour compression and median displacement."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import time
import numpy as np
import pandas as pd
import pyworld
import soundfile as sf
from grid import ROOT,folds,inputs,save
from audio46 import weight,frames,FS,track
from acoustic import resample
from confidence_noise import degrade,seed
from prepare45 import manifest
from classical import masks,classical,pack,ALGORITHMS

# First four settings interpolate in semitones, holding the speaker's median fixed.
# The extension and partial shift provide controls for the direction of an effect.
PROFILES = {'vocoder':(1.,0.),'keep75':(.75,0.),'keep50':(.5,0.),'keep25':(.25,0.),
            'expand':(1.25,0.),'halfshift':(1.,.5)}
DIR = ROOT/'contour'


def signal_views(u):
    v = np.ascontiguousarray(resample(u,44100),float)
    f,t = track(v)
    med = np.median(f[f>0])
    sp = pyworld.cheaptrick(v,f,t,FS,f0_floor=70)
    ap = pyworld.d4c(v,f,t,FS,fft_size=2*(sp.shape[1]-1))
    out = {}
    for key,(amount,shift) in PROFILES.items():
        updated = f.copy()
        voiced = f>0
        if key!='vocoder':
            pitch = med*(160/med)**shift*(f[voiced]/med)**amount
            updated[voiced] = pitch.clip(65,590)
        y = pyworld.synthesize(updated,sp,ap,FS)
        out[key] = weight(y,frames(y,track(y)))[0].astype('f')
    return out


def cache(job):
    i,key,path = job
    dest = DIR/'inputs'/f'{i}.npz'
    if not dest.exists():
        x,sr = sf.read(path)
        v = resample(x,sr,44100)
        data = [signal_views(q) for q in (v,degrade(v,'medium',seed(key)%4,key,key))]
        save(dest,key=key,**{k:np.stack([r[k] for r in data]) for k in PROFILES})
    return i


def standard(job):
    name,i,x,y,g = job
    dest = DIR/name/f'linear-{i}.npz'
    if not dest.exists():
        methods = [classical(x,y,tr) for tr in masks(g)]
        save(dest,**{k:pack([v[k] for v in methods],g)[0] for k in ALGORITHMS})
    return i


def main(workers):
    from assess import FAMILIES,NEURAL,metrics
    from nets import crossfit
    import torch
    torch.set_num_threads(1)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.20)
    start = time.monotonic()
    listing = manifest().query("name=='libri'")
    g = folds('weight').repeat(2)
    _,y = inputs('weight')
    results = []
    with ProcessPoolExecutor(workers) as pool:
        for i in pool.map(cache,[(r.i,r.key,r.path) for r in listing.itertuples()]):
            if i%20==0:
                print(i,round(time.monotonic()-start,1),flush=True)
        for name in PROFILES:
            x = np.stack([np.load(DIR/'inputs'/f'{i}.npz')[name] for i in range(len(y))]).reshape(260,72,-1)
            assert np.isfinite(x).all()
            tasks = [pool.submit(standard,(name,i,x[:,i].astype(float),y.repeat(2),g)) for i in range(72)]
            values = []
            for i in range(72):
                dest = DIR/name/f'neural-{i}.npz'
                if not dest.exists():
                    z = x[:,i].astype(float)
                    save(dest,**{k:crossfit(z,y.repeat(2),g,'weight',k,device)[0][0] for k in NEURAL})
                assert tasks[i].result()==i
                with np.load(DIR/name/f'linear-{i}.npz') as c,np.load(dest) as n:
                    values.extend([c[k] for k in ALGORITHMS]+[n[k] for k in NEURAL])
            values = np.stack(values).reshape(648,130,2)
            result = metrics(values,y,'weight')
            result['method'] = np.tile(FAMILIES,72)
            result['view'] = name
            result['i'] = np.arange(648)//9
            results.append(result)
            print(name,round(time.monotonic()-start,1),flush=True)
    table = pd.read_csv(ROOT/'weight-screen.csv')
    table['i'] = table.config%72
    table['view'] = table.pitch
    out = pd.concat([*results,table[results[0].columns]],ignore_index=True)
    out.to_csv(ROOT/'contour.csv',index=False)
    ref = out[out['view']=='vocoder']
    summary = []
    for key,p in out.groupby('view'):
        assert list(zip(p.i,p.method))==list(zip(ref.i,ref.method))
        row = dict(view=key,n=len(p),drift=p.drift.mean())
        for mic in ['o','s']:
            for field in ['mae','correct','balanced','light','long']:
                m = mic+'_'+field
                row[m] = p[m].mean()
            m = mic+'_mae'
            row[mic+'_wins'] = (p[m].values<ref[m].values-1.e-7).sum()
        summary.append(row)
    report = pd.DataFrame(summary)
    report.to_csv(ROOT/'contour-summary.csv',index=False)
    print(report.round(3).to_string(index=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=2)
    main(parser.parse_args().workers)
