"""Independent repeated speech. All comparisons are relative. No perceived weight labels."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from inner48 import DIR, save
from grid import OUT
from channels import summarize, measure, resample
from source47 import source
from source_features import simplify
from private48 import TT, DEVICES
from train043 import controls as ears


def control(job):
    i,paths = job
    dest = DIR/f'ears/{i}.npz'
    if not dest.exists():
        a,h,s,t = [],[],[],[]
        for name,x in ears.controls(i,paths):
            x = x/max(1.,abs(x).max()/.93)
            y = np.ascontiguousarray(resample(x,44100),float)
            with np.load(ears.DEST/str(i)/(name+'.npz')) as f:
                a.append(summarize(f))
                assert abs(float(f['seconds'])-len(x)/44100)<.01
            h.append(simplify(y)['reduced'])
            s.append(source(y)['vals'])
            t.append(len(x)/44100)
        save(dest,a=a,h=h,s=s,seconds=t)
    return dest


def envelope(x):
    # Robustly align energy onsets to the USB reference to within one 10 ms frame.
    v = x[:len(x)//441*441].reshape(-1,441)
    e = 10*np.log10(1.e-10+(v*v).mean(1))
    e = np.clip(e-np.quantile(e,.9),-40,5)
    return np.diff(e,n=1).clip(-10,10)


def align(x,v):
    a,b = envelope(x),envelope(v)
    # Fixed overlap to compare offsets up to +/- 3 seconds.
    n = min(len(a),len(b))-600
    grid = np.lib.stride_tricks.sliding_window_view(b[:n+600],n)
    ref = a[300:n+300]
    r = (grid@ref)/(np.linalg.norm(grid,axis=1)*np.linalg.norm(ref)+1.e-9)
    j = r.argmax()
    return int(441*(j-300)),float(r[j])


def windows(i):
    dest = DIR/f'windows/{i}.npz'
    if not dest.exists():
        waves = [np.memmap(OUT/'inputs'/f'{TT[i]}_{d}.pcm','<f8','r') for d in DEVICES]
        offsets,quality = zip(*(align(waves[0],x) for x in waves))
        lo = max(-x for x in offsets)
        hi = min(len(v)-x for v,x in zip(waves,offsets))
        length = 44100*10
        assert hi-lo>=3*length and offsets[0]==0
        # Three non-overlapping 10 second portions from early, middle and late in each take.
        starts = np.linspace(lo,hi-length,3).astype(int)
        assert np.diff(starts).min()>=length
        clips = [v[j+x:j+x+length] for j in starts for v,x in zip(waves,offsets)]
        assert all(len(v)==length for v in clips)
        dest.parent.mkdir(parents=True,exist_ok=True)
        cache = dest.with_name(f'inputs-{i}.npz')
        measure(cache,str(i),[f'part{j}' for j in range(len(clips))],clips)
        with np.load(cache) as f:
            s = [source(np.ascontiguousarray(resample(u,44100),float))['vals'] for u in clips]
            save(dest,a=f['x'],h=f['reduced'],s=s,seconds=np.full(len(s),10.),
                 quality=quality,offsets=offsets,starts=starts)
    return dest


def run(key,workers):
    from gates48 import predict,design
    from stack48 import NAMES
    from replay47 import Replay
    fn,items = (control,list(ears.jobs())) if key=='ears' else (windows,list(range(8)))
    paths = []
    with ProcessPoolExecutor(workers) as pool:
        for i,path in enumerate(pool.map(fn,items)):
            paths.append(path)
            print(i+1,'of',len(items),flush=True)
    data = {}
    for path in paths:
        with np.load(path) as f:
            for k in ['a','h','s','seconds']:
                data.setdefault(k,[]).append(f[k])
    a,h,s,t = [np.concatenate(data[k]) for k in ['a','h','s','seconds']]
    engine = Replay(a,h,s)
    pred = np.stack([engine.predict(k) for k in NAMES],axis=-1)
    x = design(pred,a,s,t)
    with np.load(DIR/'gate.npz') as f:
        p,w = predict(x,dict(f))
    save(DIR/(key+'.npz'),context=x,methods=list(p),scores=np.stack(list(p.values())),
         weights=np.stack(list(w.values())))


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('kind',choices=['ears','windows'])
    parser.add_argument('--workers',type=int,default=2)
    args = parser.parse_args()
    run(args.kind,args.workers)
