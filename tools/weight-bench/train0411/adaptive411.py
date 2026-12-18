"""Symmetric, pair-specific pitch compensation with disjoint teacher fits."""
from functools import lru_cache
import numpy as np
from scipy.linalg import solve
from relative410 import ROOT as PREV,development,design,data,cache,learn,WEIGHT,PITCH,SIZE

ROOT = PREV.parent/'weight0411'
CUES = np.r_[410,412,414:421,428:434,530:540,550:560]
VIEWS = {'pitch':[], 'harmonic':np.r_[410:434], 'timing':np.r_[530:616],
         'cues':CUES, 'spectrum':np.r_[22:182]}
REG = [.001,.01,.1]
EDIT = ['control','against','with']


@lru_cache(None)
def panel():
    d = development()
    return np.concatenate([d['x'],d['pulse']],axis=-1),d['base']


@lru_cache(None)
def examples(name):
    d = data(name)
    return design(d),d['base']


@lru_cache(None)
def stress(kind,name):
    folder = PREV/'stress' if kind=='praat' else ROOT/'rubber'
    n = {'VVD':3,'DSFD':1,'devices':6,'ears':13}[name]
    sets = [cache(folder/f'{name}-{j}.npz') for j in range(n)]
    return np.concatenate([design(d) for d in sets]),np.concatenate([d['base'] for d in sets])


def append(x,p,params):
    idx,mu,sd,beta = params
    learned = ((x[...,idx]-mu)/sd).clip(-4,4)@beta
    return np.concatenate([x,p[...,None],(.5*(p+learned))[...,None]],axis=-1)


def changes(x):
    return x[:,1]-x[:,0]


def pair(a,b):
    return np.stack([a,b],-2).reshape(-1,2,a.shape[-1])


def deliberate(x):
    t = x.reshape(-1,2,7,2,x.shape[-1])
    # Stack the original and the simulated version of each attempt at the same indices.
    out = {}
    for k,i in [('weight',WEIGHT),('pitch',PITCH),('size',SIZE)]:
        a = t[:,:,i]
        b = t[:,:,np.array(i)+1]
        for j,path in enumerate(['native','virtual']):
            out[k+'-'+path] = pair(a[...,j,:],b[...,j,:])
    return out


def shifted(x,devices=False):
    x = x.reshape(-1,3,x.shape[-1])
    if devices:
        t = x.reshape(6,4,3,-1)
        a,b = np.broadcast_arrays(t[None,:4],t[4:6,None])
    else:
        a,b = x[::2],x[1::2]
    return {k:pair(a[...,i,:],b[...,j,:]) for k,(i,j) in zip(EDIT,[(0,0),(1,2),(2,1)])}


def sym(x,ids,mu,sd):
    st = changes(x)[:,0]*12
    features = [np.ones(len(st)),np.tanh(abs(st)/4),np.minimum(2,abs(st)/6),
                ((x[:,0,0]+x[:,1,0])/2-np.log2(160))*1.5]
    if len(ids):
        z = ((x[:,:,ids]-mu[ids])/sd[ids]).clip(-4,4)
        delta = changes(z)
        features.extend([u/np.sqrt(len(ids)) for u in
                         [z.mean(1),abs(delta),delta*np.tanh(st[:,None]/2)]])
    return np.column_stack(features)


def train_rows(dev,t,edited,objective):
    rows = []
    def add(x,target,w):
        rows.append((x,np.broadcast_to(target,len(x)),np.full(len(x),w/len(x))))
    for j in (3,4):
        add(pair(dev[:,2],dev[:,j]),0,1)
    for i,j in [(0,1),(2,6),(2,7)]:
        add(pair(dev[:,i],dev[:,j]),0,.33)
    real = deliberate(t)
    for name,x in real.items():
        w = name.startswith('weight')
        desired = changes(x)[:,-1] if objective=='retain' else .23
        add(x,desired if w else 0,1 if w else .25)
    # For each of the other teachers, include both orientations of pitch intervention.
    # No held-out teacher, even a shifted copy, enters a fit.
    stress_rows = shifted(edited)
    target = changes(real['weight-native'])[:,-1] if objective=='retain' else .23
    for name,x in stress_rows.items():
        add(x,target,.5 if name=='control' else 1.)
    return [np.concatenate(v) for v in zip(*rows)]


@lru_cache(None)
def train(held=-1):
    x,b = panel()
    mask = np.arange(3)!=held
    v,p = examples('teacher')
    v = v.reshape(3,2,7,2,-1)[mask]
    t = learn(v,x)['timing-1']
    teachers = append(v,p.reshape(3,2,7,2)[mask],t)
    ev,ep = stress('praat','VVD')
    edit = append(ev.reshape(3,24,-1)[mask],ep.reshape(3,24)[mask],t)
    dev = append(x,b,t)
    step = (x[:,3:5,0]-x[:,2:3,0])*12
    movement = dev[:,3:5,-1]-dev[:,2:3,-1]
    slope = -np.sum(step*movement)/np.sum(step**2)
    mu = x[:,0].mean(0)
    sd = x[:,0].std(0).clip(1.e-5)
    params = {}
    for objective in ['retain','target']:
        pairs,y,w = train_rows(dev,teachers,edit,objective)
        d = changes(pairs)
        u = slope*d[:,0]*12
        for view,idx in VIEWS.items():
            f = sym(pairs,idx,mu,sd)*u[:,None]
            gram = (f.T*w)@f
            rhs = (f.T*w)@(y-d[:,-1]-.5*u)
            for reg in REG:
                beta = solve(gram+reg*np.eye(len(gram)),rhs,assume_a='pos')
                params[f'{view}-{objective}-{reg:g}'] = (view,beta)
    return t,mu,sd,slope,params


def evaluate(pairs,fit,only=None):
    _,mu,sd,slope,params = fit
    d = changes(pairs)
    q = d[:,-1]
    st = 12*d[:,0]
    u = st*slope
    fade = 1/(1+(st/7)**4)
    out = dict(adjusted=d[:,-2],tracker=q,full=q+u,bounded=q+fade*u)
    z = {}
    for name,(view,beta) in params.items():
        if only is not None and name not in only and name+'-fade' not in only:
            continue
        if view not in z:
            z[view] = sym(pairs,VIEWS[view],mu,sd)
        gain = (.5+z[view]@beta).clip(0,1.15)
        out[name] = q+gain*u
        out[name+'-fade'] = q+gain*fade*u
    return out


def heldout():
    x,p = examples('teacher')
    h,b = stress('praat','VVD')
    tables = []
    for j in range(3):
        fit = train(j)
        def select(a,s):
            return append(a.reshape(3,-1,616)[j],s.reshape(3,-1)[j],fit[0])
        groups = {**deliberate(select(x,p)),**shifted(select(h,b))}
        scores = {}
        for k,r in groups.items():
            a = evaluate(r,fit)
            rev = evaluate(r[:,::-1],fit)
            np.testing.assert_allclose(np.array(list(a.values())),-np.array(list(rev.values())),atol=1.e-9)
            scores[k] = a
        tables.append(scores)
    return {k:{name:np.concatenate([t[k][name] for t in tables]) for name in values}
            for k,values in tables[0].items()}
