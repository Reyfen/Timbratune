"""Reprocess actual short waveform excerpts from the 16 long rated readings."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import soundfile as sf
from channels import measure
from acoustic import resample
from confidence_noise import degrade,seed
from grid import ROOT,BANDS,save,population
from assess import weight_info
from prepare45 import manifest

DIR = ROOT/'duration'
LENGTHS = [2,4,7,10]
OFFSETS = [0.,.5,1.]


def capture(job):
    i,key,path = job
    dest = DIR/f'{i}.npz'
    if dest.exists():
        return i
    x,sr = sf.read(path)
    u = resample(x,sr,44100)
    names,waves = [],[]
    for mic,v in enumerate([u,degrade(u,'medium',seed(key)%4,key,key)]):
        for length in LENGTHS:
            n = length*44100
            assert len(v)>=n
            for j,pos in enumerate(OFFSETS):
                start = round((len(v)-n)*pos)
                names.append(f'c{mic}s{length}p{j}')
                waves.append(v[start:start+n])
    measure(dest,key,names,waves)
    return i


def quantify(ids):
    import torch
    from common import speech,kernel,weights,ridge
    from networks import fit
    from classical import masks
    torch.set_num_threads(1)
    f,y,_,long,_ = speech()
    items = []
    df = population('weight')
    for i in ids:
        with np.load(DIR/f'{i}.npz') as raw:
            assert raw['key']==df.key[i]
            items.append({k:raw[k] for k in ['v032','v040','x','reduced']})
    data = {k:np.vstack([v[k] for v in items]) for k in items[0]}
    n = len(OFFSETS)*len(LENGTHS)*2
    z = np.vstack([f['acoustic'],data['x']])
    scores = {'032':data['v032'],'040':data['v040'],'prior':np.zeros(len(ids)*n)}
    for rep in range(10):
        group = np.load(ROOT/f'fusion/{rep}.npz')['group']
        tr = masks(group)
        _,pred = fit(f['reduced'],y.repeat(2),long.repeat(2),tr,'cpu',extra=data['reduced'])
        for k in range(5):
            train = np.flatnonzero(tr[k])
            test = np.flatnonzero((group[ids*2]==k).repeat(n))
            if not len(test):
                continue
            assert not np.intersect1d(train//2,ids[test//n]).size
            gram = sum(kernel(x,train) for x in [z[:,:22],z[:,22:182],z[:,182:]])/3
            w = weights(y[train//2],long[train//2])
            v = ridge(gram,train,test+260,y[train//2],w)[:,0]
            scores['prior'][test] += (1+3*(pred[k,test]+v))*.1
    save(DIR/'scores.npz',**scores)
    full = np.load(ROOT/'channel-scores.npz')
    out = []
    label = np.digitize(y[ids],[.4,.6])
    for key,p in scores.items():
        def bands(v):
            u = np.digitize(v,BANDS if key=='prior' else [10,12.5])
            if key!='prior':
                u[(v<0)|(v>=20)|~np.isfinite(v)] = -1
            return u
        frames = p.reshape(len(ids),2,len(LENGTHS),len(OFFSETS))
        for mic in range(2):
            ref = full[key][ids,mic]
            for j,d in enumerate(LENGTHS+['full']):
                q = frames[:,mic,j] if d!='full' else np.repeat(ref[:,None],3,1)
                ok = bands(q)==label[:,None]
                correct = ok.sum(0)
                unstable = np.ptp(bands(q),axis=1)>0
                out.append(dict(method=key,mic=mic,seconds=d,start=correct[0],middle=correct[1],
                                end=correct[2],all_right=ok.all(1).sum(),any_flip=unstable.sum(),
                                mean_correct=correct.mean(),vs_full=(bands(q)!=bands(ref)[:,None]).sum(),
                                mae=abs(q-(1+6*y[ids,None])).mean() if key=='prior' else np.nan))
    report = pd.DataFrame(out)
    report.to_csv(ROOT/'duration.csv',index=False)
    print(report.round(3).to_string(index=False),flush=True)


if __name__=='__main__':
    DIR.mkdir(exist_ok=True,parents=True)
    active = np.flatnonzero(weight_info()[0])
    items = [(r.i,r.key,r.path) for r in manifest().query("name=='libri'").itertuples() if r.i in active]
    assert len(items)==16
    with ProcessPoolExecutor(2) as pool:
        for i in pool.map(capture,items):
            print(i,flush=True)
    quantify(active)
