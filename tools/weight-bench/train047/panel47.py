"""Frozen 125-reader training design. No previous router, excluded target, or derived score is an input."""
from itertools import combinations
import hashlib
import numpy as np
import pandas as pd
from grid import save,ROOT,population
from data47 import D,IX,EXT,N,M,MODELS,TAGS,source_data,features
from matrix46 import load,DEST

OUT = D/'panel'
FOLDS = OUT/'folds.npz'
REMOVED = np.array([18,23,40,46,55])
KEEP = np.setdiff1d(np.arange(N),REMOVED)
ANGLE = np.arange(EXT[-1]+1,EXT[-1]+1+N*18).reshape(N,18)
ALL = np.c_[IX,ANGLE]
R = 10
K = 5
ROUTE_COLS = [0,1,4,5,6,7,8,10,11]
FINAL = R*(K+10)
REPLAY = np.r_[ALL[REMOVED].ravel(),EXT]
LEVELS = [1,2,3,5]
SETTINGS = [(a,a,0) for a in LEVELS]
SEPARATE = SETTINGS+[(a,a,s) for s in [-1,1] for a in LEVELS]+[(a,b,0) for a in LEVELS for b in LEVELS if a!=b]
# Same scale as the approved graph, including its half-point knee and one-point normalization.
UNIT = .875-.25+.04*.875**2


def factors(y,setting):
    light,heavy,side = setting
    z = np.minimum(1,abs(y-4))
    ratio = np.where(y<4,light,heavy)
    return (ratio-1)/(ratio+1)*z*z*(3-2*z)*np.sign(4-y)


def objective(p,y,key,grad=False):
    e = p-y
    d = np.maximum(0,abs(e)-.125)
    m = np.minimum(.5,d)
    f = (1+np.sign(e)*factors(y,key))/UNIT
    cost = f*(2*m*(d-.5*m)+.04*d*d)
    if grad:
        return cost,f*np.sign(e)*(2*m+.08*d)
    return cost


def weight(y,seconds,rule,side):
    from loss47 import trial_weights
    w = trial_weights(y,seconds,rule)
    if side:
        # Specialists retain observations from the opposite side to learn counterexamples.
        w *= .25+1.5/(1+np.exp(-side*(y-4)/.35))
    return w/w.mean()


def inputs(source=False):
    with np.load(D/'base.npz') as prev:
        raw = {k:prev[k] for k in ['a','h','y']}
    v,_ = load()
    np.testing.assert_array_equal(raw['y'],v.mean(1))
    pop = population('weight')
    assert pop.speaker.nunique()==130 and pop.i.tolist()==list(range(130))
    assert np.array_equal(np.sort(v[REMOVED],axis=1),[[3,3,3,6],[2,3,3,6],[4,4,4,7],[2,3,4,4],[2,3,4,4]])
    # Refuse to train from shifted indices. Validate the public recording order using file keys.
    digest = hashlib.sha256('\n'.join(pop.key).encode()).hexdigest()
    a,h,s = [],[],[]
    for i,key in enumerate(pop.key):
        with np.load(ROOT/f'angles/{i}.npz') as z:
            assert str(z['key']).split('|')[0]==key
            a.append(z['x'])
            h.append(z['reduced'])
            if source:
                with np.load(OUT/f'angles/{i}.npz') as t:
                    assert t['key']==z['key']
                    s.append(t['vals'])
    raw['a'] = np.vstack([raw['a'],*a]).astype('d')
    raw['h'] = np.vstack([raw['h'],*h]).astype('d')
    if source:
        raw['s'] = np.vstack([source_data(),*s]).astype('d')
    raw['seconds'] = pd.read_csv(DEST/'readings.csv').query('path==0').seconds.to_numpy()
    raw['y'][REMOVED] = np.nan
    raw['seconds'][REMOVED] = np.nan
    raw['digest'] = digest
    return raw


def plan():
    rng = np.random.default_rng(470512)
    blocks = np.full((R,N),-1,dtype=int)
    for r in range(R):
        blocks[r,KEEP] = rng.permutation(len(KEEP))%K
    return blocks


def split(blocks):
    for r,g in enumerate(blocks):
        for k in range(K):
            test = np.flatnonzero(g==k)
            yield r,k,-1,np.flatnonzero((g>=0)&(g!=k)),ALL[test].ravel()
        # One shared fit for the two possible outer/inner roles. Neither side enters training.
        for k,l in combinations(range(K),2):
            held = (g==k)|(g==l)
            yield r,k,l,np.flatnonzero((g>=0)&~held),IX[held,:2].ravel()
    yield -1,-1,-1,KEEP,REPLAY


def build():
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    raw = inputs()
    g = plan()
    z = np.c_[raw['a'],raw['h']]
    assert np.isfinite(z).all() and len(z)==ANGLE.max()+1
    routes = np.full((FINAL+1,len(z)),-1,dtype=np.int8)
    masks = np.zeros((len(routes),N),bool)
    for n,(r,k,l,tr,te) in enumerate(split(g)):
        assert len(tr)==(125 if r<0 else 100 if l<0 else 75)
        assert not np.intersect1d(tr,REMOVED).size
        assert not np.intersect1d(ALL[tr],te).size
        masks[n,tr] = True
        x = z[IX[tr][:,ROUTE_COLS].ravel()]
        labels = np.tile([0,0,0,0,0,1,2,3,3],len(tr))
        scale = StandardScaler().fit(x)
        model = LogisticRegression(C=.025,class_weight='balanced',max_iter=400).fit(scale.transform(x),labels)
        routes[n,te] = model.predict(scale.transform(z[te]))
    assert n==FINAL and not masks[:,REMOVED].any()
    assert TAGS==['prior','band','room','measured']
    assert np.array_equal(g,plan())
    save(FOLDS,blocks=g,train=masks,routes=routes,kept=KEEP,removed=REMOVED,digest=raw['digest'],
         route_mu=scale.mean_,route_sd=scale.scale_,route_w=model.coef_,route_b=model.intercept_)
    print('Saved',n+1,'independent channel routers for 125 readers',raw['digest'])


def jobs(base):
    with np.load(FOLDS) as f:
        g,routes,masks = f['blocks'],f['routes'],f['train']
        assert np.array_equal(g,plan()) and f['digest']==base['digest']
    for n,(r,k,l,tr,te) in enumerate(split(g)):
        assert np.array_equal(np.flatnonzero(masks[n]),tr)
        assert not np.intersect1d(REMOVED,tr).size and np.isfinite(base['y'][tr]).all()
        route = routes[n,te]
        assert ((route>=0)&(route<4)).all()
        for arm,tag in enumerate(TAGS):
            chosen = te[route==arm]
            if len(chosen) or r<0:
                yield n,r,k,l,arm,tr,IX[tr][:,MODELS[tag]].ravel(),chosen


class Outputs:
    def __init__(self,settings):
        count = len(settings)
        self.settings = settings
        self.outer = np.full((count,R,N,52),np.nan,dtype='f')
        self.inner = np.full((count,R,K,N,2),np.nan,dtype='f')
        self.replay = np.full((count,len(REPLAY)),np.nan,dtype='f')
        self.lookup = np.full(ANGLE.max()+1,-1)
        self.lookup[ALL.ravel()] = np.arange(ALL.size)
        self.final = self.lookup.copy()
        self.final[REPLAY] = np.arange(len(REPLAY))
        self.g = plan()

    def put(self,job,p):
        n,r,k,l,arm,tr,train,te = job
        assert p.shape==(len(self.settings),len(te))
        assert np.isfinite(p).all()
        if r<0:
            self.replay[:,self.final[te]] = p
        elif l<0:
            i,j = np.divmod(self.lookup[te],52)
            self.outer[:,r,i,j] = p
        else:
            i,j = np.divmod(te,M)
            # If k is the outer fold, predictions used for selecting a model are on fold l only.
            which = np.where(self.g[r,i]==k,l,k)
            self.inner[:,r,which,i,j] = p

    def save(self,path,params):
        assert np.isfinite(self.outer[:,:,KEEP]).all() and np.isnan(self.outer[:,:,REMOVED]).all()
        ok = (self.g[:,None,:]>=0)&(self.g[:,None,:]!=np.arange(K)[None,:,None])
        assert (np.isfinite(self.inner)==ok[None,:,:,:,None]).all()
        assert np.isfinite(self.replay).all()
        save(path,settings=self.settings,outer=self.outer[:,:,KEEP],inner=self.inner[:,:,:,KEEP],
             replay=self.replay,train=KEEP,**params)


if __name__=='__main__':
    build()
