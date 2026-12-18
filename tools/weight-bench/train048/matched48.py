"""Control for the audio itself when averaging estimates over time."""
from concurrent.futures import ProcessPoolExecutor
from argparse import ArgumentParser
from itertools import islice
import numpy as np
from grid import OUT, save
from inner48 import DIR
from private48 import TT, DEVICES
from channels import measure,resample
from source47 import source


def task(i):
    dest = DIR/f'matched/{i}.npz'
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True,exist_ok=True)
    with np.load(DIR/f'windows/{i}.npz') as raw:
        offsets,starts = raw['offsets'],raw['starts']
    waves = [np.memmap(OUT/'inputs'/f'{TT[i]}_{d}.pcm','<f8','r') for d in DEVICES]
    n = 44100*10
    origin = (starts[0]+starts[-1]-2*n)//2
    clips = []
    for mode in ('joined','continuous'):
        for x,t in zip(waves,offsets):
            indices = starts if mode=='joined' else origin+np.arange(3)*n
            clips.append(np.concatenate([x[s+t:s+t+n] for s in indices]))
    assert all(len(u)==3*n for u in clips)
    # Continuous parts are views of the exact 30-second input without padding or fades.
    clips.extend([u[n*j:n*(j+1)] for j in range(3) for u in clips[4:8]])
    assert all(np.array_equal(clips[4+i],np.concatenate(clips[8+i::4])) for i in range(4))
    cache = dest.with_name(f'inputs-{i}.npz')
    measure(cache,str(i),[f'part{j}' for j in range(len(clips))],clips)
    with np.load(cache) as f:
        s = [source(np.ascontiguousarray(resample(u,44100),float))['vals'] for u in clips]
        save(dest,a=f['x'],h=f['reduced'],s=s,seconds=[len(u)/44100 for u in clips])
    return dest


def long_speech(job):
    from train043 import controls as ears
    i,paths = job
    dest = DIR/f'bookends/{i}.npz'
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True,exist_ok=True)
    n = 44100*10
    clips = []
    for _,x in islice(ears.controls(i,paths),3):
        v = x/max(1.,abs(x).max()/.93)
        assert len(v)>=n
        clips.extend([v[:n],v[-n:]])
    cache = dest.with_name(f'inputs-{i}.npz')
    measure(cache,str(i),[f'part{j}' for j in range(len(clips))],clips)
    with np.load(cache) as f:
        s = [source(np.ascontiguousarray(resample(u,44100),float))['vals'] for u in clips]
        save(dest,a=f['x'],h=f['reduced'],s=s,seconds=[10.]*len(clips))
    return dest


def run(key):
    from gates48 import predict,design
    from stack48 import NAMES
    from replay47 import Replay
    if key=='matched':
        fn,jobs = task,range(8)
    else:
        from train043 import controls as ears
        fn,jobs = long_speech,list(ears.jobs())
    with ProcessPoolExecutor(2) as pool:
        items = []
        for i,path in enumerate(pool.map(fn,jobs)):
            with np.load(path) as f:
                items.append(dict(f))
            print(i+1,flush=True)
    a,h,s,t = [np.concatenate([v[k] for v in items]) for k in ['a','h','s','seconds']]
    engine = Replay(a,h,s)
    pred = np.stack([engine.predict(k) for k in NAMES],axis=-1)
    x = design(pred,a,s,t)
    with np.load(DIR/'gate.npz') as f:
        p,w = predict(x,dict(f))
    save(DIR/(key+'.npz'),context=x,methods=list(p),scores=np.stack(list(p.values())),
         weights=np.stack(list(w.values())))


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('kind',choices=['matched','bookends'],default='matched',nargs='?')
    run(parser.parse_args().kind)
