"""Post-audit acoustic follow-up. Center cues at similar scores and pitches on training folds."""
import numpy as np
import pandas as pd
from adaptive411 import panel,ROOT,PREV,cache
from absolute411 import OLD,read,check
from drift410 import BOTH
from freeze import verify

VIEWS = {'first':[0],'slope':[1],'pair':[0,1],'four':[0,1,2,3]}
AMOUNTS = [.12,.24,.36]


def design(x,p):
    # Log pitch and the estimated weight provide context, without using the true label.
    f = (x[...,0]-np.log2(160))*1.6
    w = p-4
    return np.stack([np.ones_like(w),w,f,f*w,w*w,f*f],axis=-1)


def values(x):
    return x[...,[414,419,412,415]]*np.array([1,-1,1,1])


def train(x,p):
    z = design(x,p).reshape(-1,6)
    y = values(x).reshape(-1,4)
    beta = np.linalg.solve(z.T@z+np.diag([0,5,5,10,10,10]),z.T@y)
    error = y-z@beta
    sd = error.std(0).clip(.01)
    # Estimate how large a movement is typical for the same recording across two paths.
    motion = np.diff(error.reshape(-1,2,4),axis=1).reshape(-1,4)
    scale = np.sqrt(sd**2+motion.std(0)**2)
    return beta,scale


def residual(x,p,params):
    beta,scale = params
    return ((values(x)-design(x,p)@beta)/scale).clip(-3,3)


def variants(p,z):
    # Concentrate on uncertain middle scores. Permit only movement towards light in this test.
    window = np.exp(-.5*((p-3.65)/.50)**2)
    out = {}
    for name,ids in VIEWS.items():
        a = z[...,ids].mean(-1)
        for dose in AMOUNTS:
            out[f'{name}-{dose:g}'] = (p-dose*window*np.tanh(np.maximum(a,0))).clip(1,7)
    return out


def apply(x,p):
    return variants(p,residual(x,p,tuple(cache(ROOT/'reference.npz')[k] for k in ['beta','scale'])))


def run():
    verify()
    d = read('dev')
    tr = cache(OLD/'stack.npz')
    x,b = panel()
    p = cache(PREV/'heldout.npz')[BOTH]
    z = np.full((10,125,8,4),np.nan)
    for r,group in enumerate(d['blocks']):
        for k in range(5):
            test = group==k
            inner = tr['inner'][r,k,~test].mean(-1,dtype=float)
            params = train(x[~test,:2],inner)
            z[r,test] = residual(x[test],p[test],params)
    assert np.isfinite(z).all()
    beta,scale = train(x[:,:2],tr['outer'][:,:,:2].mean((0,3),dtype=float))
    np.savez(ROOT/'reference.npz',beta=beta,scale=scale)
    result = {BOTH:p,**variants(p,z.mean(0))}
    rows = []
    for name,q in result.items():
        m = check(q,b,d)
        r = (p[:,:2]>=3.4)&(q[:,:2]<3.4)
        gained = r[d['y']<3.4].sum()
        lost = r[d['y']>=3.4].sum()
        rows.append(dict(name=name,gained=gained,additional=lost,**m))
    df = pd.DataFrame(rows)
    df.to_csv(ROOT/'harmonics.csv',index=False)
    np.savez(ROOT/'harmonics.npz',**result)
    print(df[['name','light','mae','heavy','pitch','cost','long','gained','additional']].round(4).to_string(index=False))


if __name__=='__main__':
    run()
