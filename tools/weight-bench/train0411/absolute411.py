"""Learn bounded pitch compensation and continuous listener residuals on outer training speakers."""
import numpy as np
import pandas as pd
from scipy.special import expit
from scipy.linalg import solve
from adaptive411 import ROOT,PREV,panel,CUES,cache
from screen410 import metrics
from hybrid049 import read
from drift410 import BOTH
from protect410 import GUARD,smooth
from time49 import OLD
from freeze import verify

VIEWS = {'pitch':np.array([0]),'h1':np.array([0,412,414,419,432]),
         'shape':np.r_[0,CUES],'phase':np.r_[0,530:616],
         'combined':np.r_[0,410:434,530:616]}
STRENGTH = [.1,.5,2.]
MODES = ['steady','adapt']
RULES = ['midpoint','outward','edge']


def features(x,idx,mu,sd,mode):
    z = ((x[...,idx]-mu)/sd).clip(-4,4)
    if mode=='steady':
        return z
    # The slope of the pitch correction depends on source strength and pulse shape.
    # Gently saturate the interactions at extreme pitch.
    f = np.tanh(z[...,:1])
    return np.concatenate([z,z*f],axis=-1)


def fit(x,y,p,inner):
    # Inner estimates are held out for calculating the signed listener residual.
    # p is the training fold's scorer on matched transformations, never the outer test speakers.
    models = {}
    residual = (y[:,None]-inner).clip(-1.25,1.25)
    inward = expit((4-y[:,None])*residual*6)
    weight = (.5+inward).reshape(-1)
    target = np.stack([np.zeros_like(inner),residual*.6],-1).reshape(-1,2)
    for name,ids in VIEWS.items():
        mu,sd = x[:,0,ids].mean(0),x[:,0,ids].std(0).clip(1.e-5)
        for mode in MODES:
            z = features(x,ids,mu,sd,mode)
            a = z[:,:2].reshape(-1,z.shape[-1])
            gram = (a.T*weight)@a+.75*a.shape[1]*np.eye(a.shape[1])
            rhs = (a.T*weight)@target
            def penalty(i,j):
                delta = (z[:,i]-z[:,j]).reshape(-1,z.shape[-1])
                b = (p[:,i]-p[:,j]).reshape(-1,1)
                return (delta.T@delta)/len(i),-(delta.T@b)/len(i)
            mic,dm = penalty([1],[0])
            tract,dt = penalty([6,7],[2])
            pitch,df = penalty([3,4],[2])
            for s in STRENGTH:
                beta = solve(gram+2*mic+.3*tract+s*pitch,rhs+2*dm+.3*dt+s*df,assume_a='pos')
                for i,goal in enumerate(['null','listener']):
                    models[f'{name}-{mode}-{s:g}-{goal}'] = (ids,mu,sd,beta[:,i])
    return models


def apply(x,models):
    out = {}
    for key,(idx,mu,sd,beta) in models.items():
        z = features(x,idx,mu,sd,key.split('-')[1])
        out[key] = (z@beta).clip(-.5,.5)
    return out


def gate(p,d,rule):
    q = .35*np.tanh(d/.35)
    q = np.minimum(q,0)+np.maximum(q,0)*smooth((p-4)/.50)
    if rule=='outward':
        q = np.maximum(q,0)+np.minimum(q,0)*smooth((4-p)/.5)
    if rule=='edge':
        q = np.maximum(q,0)+np.minimum(q,0)*smooth((4.7-p)/.65)
    return (p+q).clip(1,7)


def check(p,b,d):
    y = d['y']
    stats = metrics(p[None],d)
    step = p[:,:2]-b[:,:2]
    selected = y<3.4
    stats.update(lightUp=(step[selected]>1.e-6).sum(),lightDown=(step[selected]<-1.e-6).sum(),
                 detected=((p[selected,:2]<3.4)&(b[selected,:2]>=3.4)).sum())
    return stats


def generate():
    verify()
    d = read('dev')
    orig = cache(PREV/'anchors.npz')
    tr = cache(OLD/'stack.npz')
    x,b = panel()
    y = d['y']
    np.testing.assert_array_equal(orig['blocks'],d['blocks'])
    np.testing.assert_array_equal(tr['blocks'],d['blocks'])
    np.testing.assert_allclose(b,orig['reference'].mean(0),atol=2.e-6)
    corr = {}
    for r,group in enumerate(d['blocks']):
        for k in range(5):
            test = group==k
            inner = tr['inner'][r,k,~test].mean(-1,dtype=float)
            params = fit(x[~test],y[~test],orig['p'][r,k,~test],inner)
            for key,v in apply(x[test],params).items():
                corr.setdefault(key,np.full((10,125,8),np.nan))[r,test] = v
    assert np.isfinite(list(corr.values())).all()
    np.savez(ROOT/'corrections.npz',**corr)
    from replay49 import evaluate
    from time49 import predict
    q = predict(x[...,:530].reshape(-1,530)).reshape(len(x),8,-1)
    p = evaluate(q,x[...,530:],x[...,0],d['seconds'][:,None])[...,-1]
    fits = fit(x,y,p,tr['outer'][:,:,:2].mean((0,3),dtype=float))
    np.savez(ROOT/'absolute-models.npz',**{k+'_'+str(i):u for k,f in fits.items() for i,u in enumerate(f)})


def screen():
    d = read('dev')
    base = cache(PREV/'heldout.npz')
    b = base['adjusted']
    variants = {k:base[k] for k in ['adjusted',GUARD,BOTH]}
    for k,v in cache(ROOT/'corrections.npz').items():
        for rule in RULES:
            p = gate(b,v.mean(0),rule)
            assert np.all(p[b<=4]<=b[b<=4]+1.e-9)
            variants[k+'_'+rule] = p
    df = pd.DataFrame([dict(name=k,**check(p,b,d)) for k,p in variants.items()]).set_index('name')
    ref = df.loc['adjusted']
    criteria = ['mae','light','heavy','long','mic','bias','missed','cost','big','falseLight','lightUp']
    df['passes'] = ((df[criteria]<=ref[criteria]+1.e-8).all(1)&(df.pitch<ref.pitch))
    df['utility'] = (df.mae+.3*df.long+.4*df.light+.3*df.heavy+.2*df.cost+
                     .2*df.mic+.15*df.pitch+.1*df.pitchLight+.003*df.falseLight+.01*df.missed+.01*df.big)
    df.to_csv(ROOT/'absolute.csv')
    g = df.iloc[3:]
    winners = []
    for mode in MODES:
        f = g[g.index.str.contains('-'+mode+'-')]
        eligible = f[f.passes]
        lead = (eligible if len(eligible) else f).utility.idxmin()
        winners.append(lead)
        print(mode,len(eligible),'of',len(f),'passed, reporting',lead)
    (ROOT/'absolute.txt').write_text('\n'.join(winners),encoding='utf-8')
    np.savez(ROOT/'heldout.npz',**{k:variants[k] for k in ['adjusted',GUARD,BOTH,*winners]})
    print(df.loc[winners].round(4).to_string())


def saved():
    f = cache(ROOT/'absolute-models.npz')
    keys = (ROOT/'absolute.txt').read_text(encoding='utf-8').splitlines()
    return {k:tuple(f[k.split('_')[0]+'_'+str(i)] for i in range(4)) for k in keys}


def infer(x,b):
    return {k:gate(b,v,k.split('_')[-1]) for k,v in apply(x,saved()).items()}


if __name__=='__main__':
    generate()
    screen()
