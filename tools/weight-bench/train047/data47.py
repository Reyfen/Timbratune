"""Frozen speaker splits and replay inputs. Rows end with the 84 external teacher recordings."""
import numpy as np
from grid import OUT,ROOT,save,population
from matrix46 import load
from source47 import D,CACHE,FIELDS
from light_intervene46 import TRIALS,FOLDER
from channels import NAMES
from rooms import EXTRA
from unseen_rooms import assemble,TEST,MODELS

PATHS = NAMES+EXTRA+TEST+TRIALS
N = 130
M = len(PATHS)
IX = np.arange(N*M).reshape(N,M)
EXT = np.arange(N*M,N*M+84)
TAGS = list(MODELS)
assert M==34


def build():
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    from frozen46 import infer
    x,y0,long = assemble()
    votes,scores = load()
    y = votes.mean(1)
    np.testing.assert_allclose(1+6*y0,y)
    extra = {}
    for r in population('weight').itertuples():
        with np.load(FOLDER/f'{r.i}.npz') as raw:
            assert raw['key']==r.key and list(raw['conditions'])==TRIALS
            for key in ['x','reduced']:
                extra.setdefault(key,[]).append(raw[key])
    with np.load(ROOT/'vvd/trials.npz') as v:
        t = infer(v['x'],v['reduced'])
        def combine(key):
            m = np.concatenate([x[key],np.stack(extra[key])],axis=1)
            return np.vstack([m.reshape(N*M,-1),v[key]])
        a,h = combine('x'),combine('reduced')
    assert np.isfinite(a).all() and np.isfinite(h).all()
    z = np.c_[a,h]
    group = np.stack([np.load(ROOT/f'fusion/{r}.npz')['group'][::2] for r in range(10)])
    paths = [0,1,4,5,6,7,8,10,11]
    labels = [0]*5+[1,2,3,3]
    routes = np.full((10,len(z)),-1,dtype=np.int8)
    def fit(ix):
        train = IX[ix][:,paths].ravel()
        return make_pipeline(StandardScaler(),LogisticRegression(C=.025,max_iter=400,class_weight='balanced')
                              ).fit(z[train],np.tile(labels,ix.sum()))
    for r,g in enumerate(group):
        for k in range(5):
            test = IX[g==k].ravel()
            routes[r,test] = fit(g!=k).predict(z[test])
    routes[:,EXT] = fit(np.ones(N,bool)).predict(z[EXT])
    np.testing.assert_array_equal(routes[0,EXT],t['index'])
    assert (routes>=0).all()
    with np.load(ROOT/'unseen-scores.npz') as u, np.load(FOLDER.parent/'trial-scores.npz') as v:
        ref = np.concatenate([u['hard'],v['hard'][:,15:]],axis=1)
        prior = np.concatenate([u['prior'],v['prior'][:,15:]],axis=1)
    np.testing.assert_allclose(ref[:,:2],scores['0.4.6'])
    # Replay the earlier four experts, including the control interventions.
    check = np.zeros_like(ref)
    for r in range(10):
        for j,tag in enumerate(TAGS):
            with np.load(ROOT/f'unseen-rooms/{tag}-{r}.npz') as u, np.load(FOLDER/f'{tag}-{r}.npz') as v:
                full = lambda key:np.c_[u[key],v[key][:,15:]]
                check += (full('harmonics')+full('acoustic'))*.05*(routes[r,IX]==j)
    np.testing.assert_allclose(check,ref,atol=.00005)
    save(D/'base.npz',a=a,h=h,votes=votes,y=y,long=long,group=group,routes=routes,ref=ref,prior=prior,
         teacher=t['selected'],teacher_prior=t['prior'])
    print('Replay',abs(check-ref).max(),a.shape,h.shape,flush=True)


def source_data():
    rows = []
    for r in population('weight').itertuples():
        with np.load(CACHE/f'{r.i}.npz') as v:
            assert v['key']==r.key
            rows.append(v['vals'])
    with np.load(CACHE/'examples.npz') as v:
        s = np.vstack([*rows,v['vals']]).astype(float)
    assert np.isfinite(s).all() and s.shape==(len(EXT)+N*M,5*len(FIELDS))
    return s


def features(name,data,source=None):
    if name in ['a','h']:
        return data[name]
    if name=='ah':
        return np.c_[data['a'],data['h']]
    s = source if source is not None else source_data()
    n = len(FIELDS)
    primary = [1,2,3,4,5,6,7,9,11,14,16,18,19,20,22]
    if name=='compact':
        return s[:,primary]
    if name=='s':
        return s
    if name=='sh':
        return np.c_[s[:,primary],data['h']]
    if name=='aq':
        return np.c_[data['a'],data['h'],s]
    if name=='stable':
        idx = np.array([0,2,4,5,6,9,11,14,18,19,20,22])
        return np.c_[s[:,idx],s[:,idx+n*2]-s[:,idx+n],s[:,idx+n*3]]
    raise KeyError(name)


if __name__=='__main__':
    build()
