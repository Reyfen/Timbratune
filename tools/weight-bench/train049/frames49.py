"""Measure the same speech with several overlapping and disjoint window layouts."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor,as_completed
from itertools import islice
from time import monotonic
import numpy as np
import soundfile as sf
from channels import measure,resample,paths
from source47 import source
from grid import OUT,save,population
from private48 import TT,DEVICES
from train043 import controls as ears
from panel47 import KEEP

DIR = OUT/'weight049'
OLD = OUT/'weight048'
RATE = 44100
SCHEMES = {'whole':(0,0),'6s':(6,6),'6s-half':(6,3),'10s':(10,10),
           '10s-half':(10,5),'10s-quarter':(10,2.5),'15s':(15,15),'15s-half':(15,7.5)}


def intervals(n):
    rows = {}
    for name,(length,step) in SCHEMES.items():
        w = min(n,length*RATE) if length else n
        count = int(np.ceil((n-w)/(step*RATE)))+1 if w<n else 1
        # Evenly redistribute the starts to include both endpoints. No padded tail.
        starts = np.linspace(0,n-w,count).round().astype(int)
        assert starts[0]==0 and starts[-1]+w==n and (np.diff(starts)<=w).all()
        rows[name] = [(int(t),int(t+w)) for t in starts]
    return rows


def tt(i):
    with np.load(OLD/f'windows/{i}.npz') as raw:
        offsets,starts = raw['offsets'],raw['starts']
    n = RATE*10
    origin = (starts[0]+starts[-1]-2*n)//2
    for t,dev in zip(offsets,DEVICES):
        x = np.memmap(OUT/'inputs'/f'{TT[i]}_{dev}.pcm','<f8','r')
        u = x[origin+t:origin+t+3*n]
        assert len(u)==3*n
        yield u


def libri(key):
    v,sr = sf.read(OUT/'libri'/(key+'.wav'))
    return tuple(islice(paths(resample(v,sr,44100),key),2))


def audio(job):
    corpus,i,info = job
    if corpus=='tt':
        return list(tt(i))
    if corpus=='ears':
        return [v/max(1.,abs(v).max()/.93) for _,v in islice(ears.controls(*info),3)]
    assert corpus=='rated' and i in KEEP
    return libri(info)


def extract(waves,dest,whole=False):
    import tempfile
    dest.mkdir(parents=True,exist_ok=True)
    records = []
    for group,x in enumerate(waves):
        spans = [(0,len(x))] if whole else sorted(set(k for row in intervals(len(x)).values() for k in row))
        records.extend((group,len(x),a,b) for a,b in spans)
    meta = np.array(records)
    result = []
    for j in range(0,len(meta),20):
        u = [waves[ch][a:b] for ch,n,a,b in meta[j:j+20]]
        with tempfile.TemporaryDirectory(dir=dest) as folder:
            from pathlib import Path
            f = Path(folder)/'probe.npz'
            measure(f,'audio',[f'w{k}' for k in range(len(u))],u)
            with np.load(f) as raw:
                a,h = raw['x'],raw['reduced']
        for k,v in enumerate(u):
            data = source(np.ascontiguousarray(resample(v,RATE),float))
            result.append((a[k],h[k],data['vals'],int(data['stable'].sum())))
    values = {key:np.stack(t) for key,t in zip(['a','h','s','support'],zip(*result))}
    assert all(np.isfinite(v).all() for v in values.values())
    return dict(meta=meta,**values)


def task(job):
    name,i,_ = job
    dest = DIR/name/f'{i}.npz'
    if not dest.exists():
        save(dest,**extract(audio(job),dest.parent))
    with np.load(dest) as f:
        return name,i,len(f['meta'])


def jobs(name):
    if name=='tt':
        return [(name,i,None) for i in range(len(TT))]
    if name=='ears':
        return [(name,i,info) for i,info in enumerate(ears.jobs())]
    keys = population('weight').key
    with np.load(OLD/'stack.npz') as f:
        assert np.array_equal(f['keep'],KEEP)
        return [(name,int(i),keys[i]) for i in KEEP[f['long']]]


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('corpora',nargs='+',choices=['rated','tt','ears'])
    parser.add_argument('--workers',type=int,default=4)
    args = parser.parse_args()
    start = monotonic()
    work = [job for name in args.corpora for job in jobs(name)]
    print(len(work),'recordings',flush=True)
    with ProcessPoolExecutor(args.workers) as pool:
        pending = [pool.submit(task,job) for job in work]
        total = 0
        for n,f in enumerate(as_completed(pending),1):
            name,i,count = f.result()
            total += count
            print(n,len(work),name,i,count,total,round(monotonic()-start,1),flush=True)
