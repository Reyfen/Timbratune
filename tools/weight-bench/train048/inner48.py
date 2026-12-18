"""Train an extra inner layer so even the pair choice for a selector example has never seen its speaker."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import time
import numpy as np
from panel47 import (OUT, KEEP, REMOVED, IX, MODELS, ROUTE_COLS, R, K, N, M,
                     plan, inputs, features, save)
from sweep47 import PANEL

DIR = OUT.parents[1]/'weight048'
CACHE = DIR/'inner'
TRIPLES = list(combinations(range(K),3))
GATE = ['k-a-density','n-h-density']
STATE = {}


def routes():
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    base = inputs(False)
    z = np.c_[base['a'],base['h']]
    g = plan()
    rt = np.full((R,len(TRIPLES),N,2),-1,dtype='i1')
    fit = np.zeros(rt.shape[:-1],dtype=bool)
    for r,group in enumerate(g):
        for k,tri in enumerate(TRIPLES):
            te = np.flatnonzero(np.isin(group,tri))
            tr = np.setdiff1d(KEEP,te)
            assert len(te)==75 and len(tr)==50
            fit[r,k,tr] = True
            rows = z[IX[tr][:,ROUTE_COLS].ravel()]
            mu = StandardScaler().fit(rows)
            model = LogisticRegression(C=.025,class_weight='balanced',max_iter=400)
            model.fit(mu.transform(rows),np.tile([0,0,0,0,0,1,2,3,3],len(tr)))
            rt[r,k,te] = model.predict(mu.transform(z[IX[te,:2].ravel()])).reshape(-1,2)
    assert not fit[:,:,REMOVED].any()
    save(DIR/'routes.npz',rt=rt,fit=fit,blocks=g,digest=base['digest'])
    print('Trained 100 new innermost channel selectors')


def jobs(base):
    with np.load(DIR/'routes.npz') as f:
        assert base['digest']==f['digest'] and np.array_equal(f['blocks'],plan())
        rt,fit = f['rt'],f['fit']
    for r,g in enumerate(plan()):
        for k,tri in enumerate(TRIPLES):
            tr = np.flatnonzero(fit[r,k])
            assert len(tr)==50 and np.isfinite(base['y'][tr]).all()
            assert np.array_equal(np.sort(np.r_[tr,np.flatnonzero(np.isin(g,tri))]),KEEP)
            for arm,cols in enumerate(MODELS.values()):
                test = IX[:,:2][rt[r,k]==arm]
                if len(test):
                    assert np.isin(g[test//M],tri).all()
                    yield 10*r+k,r,k,-1,arm,tr,IX[tr][:,cols].ravel(),test


def train(name,device='cuda'):
    dest = CACHE/(name+'.npz')
    if dest.exists():
        return name,'cached'
    if not STATE:
        base = inputs(True)
        STATE.update(base=base,jobs=list(jobs(base)))
    base,items = STATE['base'],STATE['jobs']
    kind,view,rule,opts = PANEL[name]
    x = features(view,base,base['s'])
    specs = [(5,5,0)]+([(1,1,0)] if name in GATE else [])
    out = np.full((len(specs),R,len(TRIPLES),N,2),np.nan,dtype='f')
    def put(job,p):
        _,r,k,_,_,_,_,te = job
        out[:,r,k,te//M,te%M] = p
    if kind=='k':
        from convex47 import fit
        for job in items:
            _,_,_,_,_,tr,u,t = job
            p = fit(x[u],x[t],base['y'][tr],base['seconds'][tr],rule,specs,
                    opts.get('reg',1.5),opts.get('pair',2.))
            put(job,p)
    else:
        from net47 import fit
        for offset in range(0,len(items),24):
            block = items[offset:offset+24]
            results,_ = fit(x,base,block,specs,rule,opts.get('steps',48),5,device,481000+offset,
                            opts.get('aux'),opts.get('amount',0.),opts.get('size',32))
            for job,p in zip(block,results):
                put(job,p)
    mask = np.stack([np.isin(plan(),tri) for tri in TRIPLES],axis=1)
    assert (np.isfinite(out)==mask[None,:,:, :,None]).all()
    save(dest,pred=out[:,:,:,KEEP],specs=specs,digest=base['digest'],kept=KEEP)
    return name,len(items)


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('kind',choices=['routes','n','k'])
    parser.add_argument('--device',default='cuda')
    parser.add_argument('--workers',type=int,default=3)
    args = parser.parse_args()
    start = time.monotonic()
    keys = [k for k in PANEL if k.startswith(args.kind+'-')]
    def progress(i,result):
        print(i+1,'of',len(keys),*result,round(time.monotonic()-start,1),flush=True)
    if args.kind=='routes':
        routes()
    elif args.kind=='k':
        with ProcessPoolExecutor(args.workers) as pool:
            for i,result in enumerate(pool.map(train,keys)):
                progress(i,result)
    else:
        import torch
        torch.set_num_threads(1)
        for i,k in enumerate(keys):
            progress(i,train(k,args.device))
