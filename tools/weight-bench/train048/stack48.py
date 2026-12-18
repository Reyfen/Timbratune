"""Reconstruct the original three candidates at two levels of held-out speakers."""
from itertools import combinations
import numpy as np
from scipy.special import expit
from inner48 import CACHE, DIR, GATE, TRIPLES, PANEL, R, K, KEEP, OUT, save
from results47 import NEW, FOCUS, EVEN, OLD
from evaluate47 import read_models, recipes, title, references, GRADE, BLOCK
from cross47 import scores, combine

NN = [key for key in PANEL if key.startswith('n-')]
KK = [key for key in PANEL if key.startswith('k-')]
NAMES = [NEW,FOCUS,EVEN]


def saved():
    parts = {}
    for key in PANEL:
        with np.load(CACHE/(key+'.npz')) as file:
            assert np.array_equal(file['kept'],KEEP)
            pred = file['pred']
            for (s,b,t),row in zip(file['specs'],pred):
                assert s==b and t==0
                parts[key,s] = row
    return parts


def gather(parts,r,k,l):
    # Score the pair search on the other 75 speakers. Each is predicted by a fit on 50.
    roles = []
    for m in sorted(set(range(K))-{k,l}):
        tri = TRIPLES.index(tuple(sorted((k,l,m))))
        ix = np.flatnonzero(BLOCK[r]==m)
        roles.append((tri,ix))
    valid = np.concatenate([ix for _,ix in roles])
    assert len(valid)==75 and not np.isin(BLOCK[r,valid],[k,l]).any()
    def get(key,s=5):
        row = parts[key,s]
        return np.concatenate([row[r,t,ix] for t,ix in roles]).ravel()
    gate = expit((4-.5*(get(GATE[0],1)+get(GATE[1],1)))/.35)
    n,m = (np.stack([get(key) for key in keys]) for keys in [NN,KK])
    assert all(np.isfinite(v).all() for v in [gate,n,m])
    return valid,n,m,gate


def build():
    y,long = references()
    parts = saved()
    data = read_models()
    catalog = {title(key):q for key,q in recipes(data)}
    focus = catalog[FOCUS].inner
    gate = expit((4-catalog['pair/density/1-1'].inner)/.35)
    tr = np.full((R,K,len(y),2,3),np.nan,dtype='f')
    tr[...,1] = focus
    choices = np.zeros((R,len(TRIPLES),2,2),dtype=int)
    for r in range(R):
        for j,(k,l) in enumerate(combinations(range(K),2)):
            valid,n,m,g = gather(parts,r,k,l)
            for s,(mode,col) in enumerate([('light-net',0),('equal',2)]):
                risk = scores(n,m,g,mode,y[valid].repeat(2))
                a,b = np.unravel_index(risk.argmin(),risk.shape)
                choices[r,j,s] = [a,b]
                for test,hold in [(k,l),(l,k)]:
                    ix = np.flatnonzero(BLOCK[r]==hold)
                    # These scores were fitted on 75, excluding both the selector and test folds.
                    u,v = (data[key,5,5,0].inner[r,test,ix] for key in (NN[a],KK[b]))
                    tr[r,test,ix,:,col] = combine(u,v,gate[r,test,ix],mode)
    ok = BLOCK[:,None,:]!=np.arange(K)[None,:,None]
    assert (np.isfinite(tr)==ok[:,:,:,None,None]).all()
    # Recover the 52 paths for every held-out speaker, including channel and source tests.
    import pandas as pd
    picks = pd.read_csv(OUT/'cross-picks.csv')
    outer = np.full((R,len(y),52,3),np.nan,dtype='f')
    outer[...,1] = catalog[FOCUS].outer
    gate = expit((4-catalog['pair/density/1-1'].outer)/.35)
    for row in picks[picks.id.isin([NEW,EVEN])].itertuples():
        r,k = row.repeat,row.fold
        ix = BLOCK[r]==k
        u,v = (data[key,5,5,0].outer[r,ix] for key in [row.net,row.kernel])
        outer[r,ix,:,NAMES.index(row.id)] = combine(u,v,gate[r,ix],row.id.split('/')[1])
    assert np.isfinite(outer).all()
    from results47 import read
    _,p,rep,external,yy,ll = read()
    assert np.array_equal(y,yy) and np.array_equal(long,ll)
    for j,key in enumerate(NAMES):
        np.testing.assert_allclose(outer[...,j].mean(0,dtype=float),p[key],atol=2.e-6)
        np.testing.assert_allclose(outer[:,:,:2,j],rep[key],atol=2.e-6)
    save(DIR/'stack.npz',inner=tr,outer=outer,choices=choices,keep=KEEP,
         replay=np.stack([external[n] for n in NAMES],-1),names=NAMES,y=y,long=long,
         old=p[OLD],old_replay=external[OLD],blocks=BLOCK)
    print('Matched all original predictions. Prepared',ok.sum(),'held-out examples for choosing methods.')


if __name__=='__main__':
    build()
