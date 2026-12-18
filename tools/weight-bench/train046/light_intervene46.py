"""Signal sensitivity with each speaker excluded from all training, including the detector."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import pyworld
from scipy.ndimage import map_coordinates
import time
from matrix46 import DEST,load
from light_audio46 import waves,FS,track
from channels import NAMES,measure
from rooms import EXTRA
from grid import ROOT,population,save
from acoustic import resample

TRIALS = ['world','pitch_down','pitch_up','fixed160','tract_down','tract_up','h1_down','h1_up','gain_down']
FOLDER = DEST/'interventions'


def prepared(v):
    f,t = track(v)
    sp = pyworld.cheaptrick(v,f,t,FS,f0_floor=70)
    ap = pyworld.d4c(v,f,t,FS,fft_size=2*(sp.shape[1]-1))
    return f,sp,ap


def render(x,mode,analysis=None):
    if mode=='gain_down':
        return x*.25118864315
    f,sp,ap = analysis if analysis is not None else prepared(x)
    if mode in ['pitch_down','pitch_up']:
        f = f*2**((3 if mode=='pitch_up' else -3)/12)
    elif mode=='fixed160':
        f = np.where(f>0,160.,0.)
    elif mode in ['tract_down','tract_up']:
        factor = .92 if mode=='tract_down' else 1.08
        # Warps the entire smooth envelope including the source slope, not a pure tract intervention.
        rows,cols = np.indices(sp.shape)
        sp = map_coordinates(sp,[rows,cols/factor],order=1,mode='nearest')
    elif mode in ['h1_down','h1_up']:
        hz = np.linspace(0,FS/2,sp.shape[1])
        curve = np.exp(-.5*((hz[None]/f.clip(70)[:,None]-1)/.23)**2)
        delta = 6 if mode=='h1_up' else -6
        sp = sp*10**(delta*curve*(f[:,None]>0)/10)
    else:
        assert mode=='world'
    u = pyworld.synthesize(f,sp,ap,FS)[:len(x)]
    assert len(u)==len(x)
    u = u*np.linalg.norm(x)/np.linalg.norm(u)
    return u/max(1.,abs(u).max()/.93)


def trial(i):
    dest = FOLDER/f'{i}.npz'
    if not dest.exists():
        key = population('weight').key.iloc[i]
        x = next(waves(i))
        a = prepared(x)
        items = [resample(render(x,c,a),FS,44100) for c in TRIALS]
        measure(dest,key,TRIALS,items)
    return i


def crossfit():
    import torch
    from room_fit import routing,inputs
    from unseen_rooms import MODELS
    from channel_fit import compare
    torch.set_num_threads(1)
    data,y,long = inputs()
    extra = []
    for r in population('weight').itertuples():
        with np.load(FOLDER/f'{r.i}.npz') as raw:
            assert raw['key']==r.key and list(raw['conditions'])==TRIALS
            extra.append({k:raw[k] for k in data})
    x = {k:np.concatenate([v,np.stack([a[k] for a in extra])],axis=1) for k,v in data.items()}
    names = NAMES+EXTRA+TRIALS
    p = compare(x,y,long,names,MODELS,FOLDER)
    p.update(routing(x,True,FOLDER,names,'light-study/trial-detector.csv'))
    with np.load(ROOT/'measured-scores.npz') as prev:
        for key in ['prior','hard']:
            np.testing.assert_allclose(p[key][:,:15],prev[key],atol=.00005)
    save(DEST/'trial-scores.npz',**p)


def report():
    votes,scores = load()
    y = votes.mean(1)
    light = y<3.4
    near = (y>=3.4)&(y<4.)
    miss = light&(scores['0.4.6'][:,0]>=3.4)
    table = []
    with np.load(DEST/'trial-scores.npz') as raw:
        for key in ['hard','prior','prior_acoustic','prior_harmonics']:
            p = raw[key]
            for i,trial_name in enumerate(TRIALS):
                base = p[:,0] if trial_name in ('gain_down','world') else p[:,15]
                change = p[:,15+i]-base
                for tag,sel in [('all',np.ones(130,bool)),('light',light),('miss',miss),('near',near)]:
                    a,b = base[sel],p[sel,15+i]
                    table.append(dict(model=key,condition=trial_name,subset=tag,n=sel.sum(),
                          median=np.median(change[sel]),mean_abs=np.mean(abs(change[sel])),
                          lower=(b<a).sum(),heavier=(b>a).sum(),entered_light=((a>=3.4)&(b<3.4)).sum(),
                          left_light=((a<3.4)&(b>=3.4)).sum(),light=(b<3.4).sum()))
    result = pd.DataFrame(table)
    result.to_csv(DEST/'interventions.csv',index=False)
    print(result.query("model=='hard' and subset in ['all','miss']").round(3).to_string(index=False))


if __name__=='__main__':
    FOLDER.mkdir(parents=True,exist_ok=True)
    t = time.monotonic()
    with ProcessPoolExecutor(4) as pool:
        for i in pool.map(trial,range(130)):
            if (i+1)%10==0 or i==0:
                print(i+1,round(time.monotonic()-t,1),flush=True)
    crossfit()
    report()
