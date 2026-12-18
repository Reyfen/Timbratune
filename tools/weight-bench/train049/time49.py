"""Matched estimates across time with speaker-held-out fits for rated speech."""
from argparse import ArgumentParser
import numpy as np
import pandas as pd
from panel47 import objective,KEEP,plan,R,K
from fit49 import Fold,selections
from frames49 import jobs,intervals,SCHEMES,DIR,OLD,save
from replay47 import Replay
from stack48 import NAMES
from assess48 import actual
from gates48 import GRADE

MODELS = ['split','focus','even','all']
POOLS = ['mean','median','coverage','support']


def read(file):
    with np.load(file) as raw:
        return dict(raw)


def predict(x):
    engine = Replay(*np.split(x,[374,410],axis=-1))
    return np.stack([engine.predict(key) for key in NAMES],axis=-1)


def pack(data):
    return np.column_stack([data[f] for f in ['a','h','s']]).astype(float)


def score(name,data):
    sizes = [len(item['meta']) for item in data]
    x = np.concatenate([pack(item) for item in data])
    if name!='rated':
        p = predict(x)
    else:
        ids = np.repeat([job[1] for job in jobs(name)],sizes)
        assert np.isin(ids,KEEP).all()
        choices = selections()
        raw = np.full((R,len(x),3),np.nan)
        for b in range(R*K):
            r,k = divmod(b,K)
            use = plan()[r,ids]==k
            if use.any():
                model = Fold(b,choices)
                assert not np.isin(ids[use],model.train).any()
                raw[r,use] = model.predict(*np.split(x[use],[374,410],axis=1))
        assert np.isfinite(raw).all()
        p = raw.mean(0)
    return np.split(np.c_[p,p.mean(1)],np.cumsum(sizes)[:-1])


def coverage(spans):
    # Equal contribution from each moment, even when the middle has more overlapping windows.
    pts = np.unique(spans)
    low,high = np.asarray(spans).T
    active = (low[None,:]<=pts[:-1,None])&(high[None,:]>=pts[1:,None])
    assert np.all(active.sum(1)>0)
    return (np.diff(pts)/active.sum(1))@active


def pool(values,spans,support):
    w = coverage(spans)
    return np.stack([values.mean(0),np.median(values,axis=0),
                     np.average(values,axis=0,weights=w),
                     np.average(values,axis=0,weights=w*np.sqrt(np.maximum(1,support)))])


def summarize(data,values):
    records = []
    for group in np.unique(data['meta'][:,0]):
        ids = np.flatnonzero(data['meta'][:,0]==group)
        n = data['meta'][ids[0],1]
        lookup = {tuple(data['meta'][i,2:]):i for i in ids}
        rows = []
        for spans in intervals(n).values():
            take = np.array([lookup[s] for s in spans])
            rows.append(pool(values[take],spans,data['support'][take]))
        records.append(np.stack(rows))
    return np.stack(records)


def rated(p,y):
    err = abs(p-y[:,None])
    return dict(mae=err.mean(),clean=err[:,0].mean(),mic=err[:,1].mean(),big=(err>1).sum(),
                cost=objective(p,y[:,None],GRADE).mean(),gap=abs(p[:,0]-p[:,1]).mean())


def experiment(name):
    data = [read(DIR/name/f'{i}.npz') for _,i,_ in jobs(name)]
    pred = score(name,data)
    result = np.stack([summarize(d,p) for d,p in zip(data,pred)])
    print(name,len(result),sum(map(len,pred)),result.shape)
    if name=='rated':
        ref = read(OLD/'stack.npz')
        baseline = ref['outer'][:,ref['long'],:2].mean(0,dtype=float)
        y = ref['y'][ref['long']]
    elif name=='tt':
        baseline = read(OLD/'matched.npz')['context'][:,:3].reshape(8,5,4,3)[:,1]
    else:
        baseline = read(OLD/'ears.npz')['context'][:,:3].reshape(37,10,3)[:,:3]
    error = abs(result[:,:,0,0,:3]-baseline)
    print('Full-file replay error',error.max(),error.mean(),flush=True)
    # channel_fit.get_inputs replaces the rated CAM rows with older direct-resample embeddings.
    # All windows and the within-study control use one consistent WAV extraction here.
    if name=='rated':
        from panel47 import inputs,IX
        base = inputs(True)
        keys = [j for _,j,_ in jobs(name)]
        ref_x = pack(base)[IX[keys,:2].ravel()]
        measured = np.vstack([pack(d)[d['meta'][:,1]==d['meta'][:,3]-d['meta'][:,2]] for d in data])
        np.testing.assert_allclose(measured[:,:182],ref_x[:,:182],atol=1.e-6)
        np.testing.assert_allclose(measured[:,374:],ref_x[:,374:],atol=1.e-6)
        a,b = measured[:,182:374],ref_x[:,182:374]
        similarity = (a*b).sum(1)/np.linalg.norm(a,axis=1)/np.linalg.norm(b,axis=1)
        assert similarity.min()>.998 and error.max()<.01
        print('Lowest CAM similarity',similarity.min())
    else:
        assert error.max()<.0001
    save(DIR/f'time-{name}.npz',p=result,methods=MODELS,schemes=list(SCHEMES),pools=POOLS)
    rows = []
    for i,window in enumerate(SCHEMES):
        for j,mode in enumerate(POOLS):
            for k,model in enumerate(MODELS):
                q = result[:,:,i,j,k]
                if name=='rated':
                    d = rated(q,y)
                elif name=='tt':
                    d = actual(q)
                else:
                    d = dict(words=abs(q[:,0]-q[:,1]).mean(),gap=abs(q[:,0]-q[:,2]).mean())
                rows.append(dict(window=window,method=mode,model=model,**d))
    df = pd.DataFrame(rows)
    df.to_csv(DIR/f'time-{name}.csv',index=False)
    print(df.query("method=='mean' and model=='all'").round(4).to_string(index=False),flush=True)


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('corpora',nargs='+',choices=['rated','tt','ears'])
    for corpus in parser.parse_args().corpora:
        experiment(corpus)
