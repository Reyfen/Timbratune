"""Recreate only the outer 0.4.7 checkpoints used by the three 0.4.8 candidates."""
from argparse import ArgumentParser
from collections import defaultdict
from time import monotonic
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from panel47 import (OUT, FOLDS, R, K, KEEP, MODELS, IX, ALL, ROUTE_COLS, SEPARATE, SETTINGS,
                     inputs, plan, jobs, features, save)
from frames49 import DIR, OLD
from sweep47 import PANEL, DEEP
from stack48 import NAMES
from kernel47 import matrix

FOLDER = DIR/'checkpoints'
AC = 'k-a-density'
HN = 'n-h-density'


def selections():
    choices = pd.read_csv(OUT/'cross-picks.csv')
    keys = {}
    for pair in choices[choices.id.isin(NAMES)].itertuples():
        assert pair.nr==pair.kr==5
        keys[pair.repeat*K+pair.fold,NAMES.index(pair.id)] = (pair.net,pair.kernel)
    assert len(keys)==2*R*K
    return keys


def location(b,name):
    return FOLDER/f'{b}-{name}.npz'


def export(device):
    import torch
    import net47,convex47
    torch.set_num_threads(1)
    start = monotonic()
    raw = inputs(True)
    work = list(jobs(raw))
    ordered = [t for t in work if len(t[5])==100]
    offset = sum(len(t[5])==75 for t in work)
    assert len(ordered)==R*K*4
    chosen = selections()
    needed = defaultdict(set)
    z = np.c_[raw['a'],raw['h']]
    with np.load(FOLDS) as f:
        previous = f['routes']
    for b in range(R*K):
        r,k = divmod(b,K)
        tr = KEEP[plan()[r,KEEP]!=k]
        te = ALL[KEEP[plan()[r,KEEP]==k]].ravel()
        assert len(tr)==100 and not np.isin(ALL[tr],te).any()
        x = z[IX[tr][:,ROUTE_COLS].ravel()]
        scale = StandardScaler().fit(x)
        gate = LogisticRegression(C=.025,class_weight='balanced',max_iter=400)
        gate.fit(scale.transform(x),np.tile([0,0,0,0,0,1,2,3,3],len(tr)))
        assert np.array_equal(gate.predict(scale.transform(z[te])),previous[r*15+k,te])
        save(location(b,'route'),train=tr,mean=scale.mean_,sd=scale.scale_,w=gate.coef_,bias=gate.intercept_)
        for key in [AC,HN,*chosen[b,0],*chosen[b,2]]:
            needed[key].add(b)
    for name,folds in sorted(needed.items(),reverse=True):
        if all(location(b,name).exists() for b in folds):
            continue
        kind,view,rule,opt = PANEL[name]
        x = features(view,raw,raw['s'])
        # All original objective rows were independent. Keep the original batch geometry and seed sequence.
        settings = SEPARATE if name in DEEP else SETTINGS
        keep = [(5,5,0)]
        if name in (AC,HN):
            keep += [(1,1,0),(5,5,1 if name==AC else -1)]
        out = {b:{} for b in folds}
        if kind=='k':
            for _,r,k,_,arm,tr,u,_ in ordered:
                b = r*K+k
                if b not in folds:
                    continue
                params = {}
                convex47.fit(x[u],x[u[:1]],raw['y'][tr],raw['seconds'][tr],rule,keep,
                             opt.get('reg',1.5),opt.get('pair',2.),params)
                out[b].update({f'{arm}_{key}':v for key,v in params.items()})
        else:
            size,aux = opt.get('size',32),opt.get('aux')
            batch = min(24,max(2,int(120/(len(settings)*max(1,x.shape[1]/120)*(2 if aux else 1)))))
            for startrow in range(0,len(ordered),batch):
                block = ordered[startrow:startrow+batch]
                if not any(r*K+k in folds for _,r,k,*_ in block):
                    continue
                # Snapshot mode uses a unique slot key for each independent model in this batch.
                items = [(-1,-1,-1,-1,i,t[5],t[6],t[7][:1]) for i,t in enumerate(block)]
                _,snap = net47.fit(x,raw,items,settings,rule,opt.get('steps',48),5,device,
                                   470100+offset+startrow,aux,opt.get('amount',0.),size)
                for i,(_,r,k,_,arm,*_) in enumerate(block):
                    b = r*K+k
                    if b not in folds:
                        continue
                    for key in ['mean','sd',*[f'p{j}' for j in range(6)]]:
                        v = snap[f'{i}_{key}']
                        if key.startswith('p'):
                            v = v[[settings.index(item) for item in keep]]
                        out[b][f'{arm}_{key}'] = v
        for b,params in out.items():
            assert len(params)==(16 if kind=='k' else 32)
            save(location(b,name),settings=keep,**params)
        print(name,len(folds),round(monotonic()-start,1),flush=True)


class Fold:
    def __init__(self,b,chosen):
        self.b,self.chosen = b,chosen
        self.params = {}
        for name in set(['route',HN,AC,*chosen[b,0],*chosen[b,2]]):
            with np.load(location(b,name)) as f:
                self.params[name] = dict(f)
        self.train = self.params['route']['train']

    def predict(self,a,h,s,route=None):
        data = dict(a=np.asarray(a,float),h=np.asarray(h,float),s=np.asarray(s,float))
        if route is None:
            f = self.params['route']
            u = (np.c_[a,h]-f['mean'])/f['sd']
            route = (u@f['w'].T+f['bias']).argmax(1)
        scores = {}
        for name,f in self.params.items():
            if name=='route':
                continue
            x = features(PANEL[name][1],data,data['s'])
            p = np.full((len(f['settings']),len(x)),np.nan)
            for arm in np.unique(route):
                def get(key):
                    return f[f'{arm}_{key}']
                ix = route==arm
                q = (x[ix]-get('mean'))/get('sd')
                if name.startswith('k-'):
                    coef = get('coeff')
                    p[:,ix] = (coef[:,:1]+coef[:,1:]@matrix(q.clip(-5,5),get('basis')).T).clip(1,7)
                else:
                    v = q.clip(-4,4).astype('f')
                    for j in [0,2,4]:
                        v = v@get(f'p{j}')+get(f'p{j+1}')
                        if j<4:
                            v *= expit(v)
                    p[:,ix] = 1+6*expit(v[...,0]).mean(1)
            assert np.isfinite(p).all()
            scores[name] = p
        w = expit((4-.5*(scores[HN][1]+scores[AC][1]))/.35)
        n,k = self.chosen[self.b,0]
        u,v = self.chosen[self.b,2]
        return np.c_[w*scores[n][0]+(1-w)*scores[k][0],w*scores[HN][2]+(1-w)*scores[AC][2],
                     .5*(scores[u][0]+scores[v][0])]


def verify():
    raw = inputs(True)
    with np.load(OLD/'stack.npz') as f:
        ref = f['outer']
    chosen = selections()
    delta = []
    for b in range(R*K):
        r,k = divmod(b,K)
        mask = plan()[r,KEEP]==k
        model = Fold(b,chosen)
        assert np.array_equal(model.train,KEEP[~mask])
        ix = ALL[KEEP[mask]].ravel()
        p = model.predict(*(raw[key][ix] for key in ['a','h','s']))
        err = abs(p-ref[r,mask].reshape(-1,3)).max()
        delta.append(err)
    print('Maximum disagreement over 195,000 candidate scores',max(delta))
    assert max(delta)<5.e-5


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('--device',default='cuda')
    parser.add_argument('--verify',action='store_true')
    args = parser.parse_args()
    if not args.verify:
        export(args.device)
    verify()
