"""Train an additive nuisance correction from paired speech, using only training speakers."""
import numpy as np
from scipy.special import expit
from scipy.linalg import solve
from anchor410 import ROOT,development,cache
from hybrid049 import read
from freeze import verify

VIEWS = {'pitch':np.array([0]),'basic':np.arange(22),'harmonic':np.r_[0,374:530],
         'balance':np.r_[0,22:182],'embedding':np.r_[0,182:374],
         'source':np.r_[0:22,374:530,530:616],'phase':np.r_[0,530:616],
         'all':np.arange(616)}
# A cap close to zero on positive shifts at low predicted weights preserves clear light estimates.
GUARDS = ['free','light','edges','light-offset']
STRENGTH = [.25,1.,4.,16.]


def regress(x,y,p,inner):
    assert x.shape[1:]==(8,616)
    # Keep a null target and a partial residual correction as separate experiments.
    # Inner estimates for the residual have not seen the training person they predict.
    weights = 1+1.5*expit((3.45-y)/.2)
    responses = np.stack([np.zeros_like(inner),.4*(y[:,None]-inner)],-1).reshape(-1,2)
    assert np.isfinite(responses).all()
    models = {}
    for view,idx in VIEWS.items():
        v = x[...,idx]
        mu = v[:,:2].mean((0,1))
        sd = v[:,:2].std((0,1)).clip(1.e-5)
        z = ((v-mu)/sd).clip(-4,4)
        a = z[:,:2].reshape(-1,len(idx))
        w = np.repeat(weights/2,2)
        gram = (a.T*w)@a+.5*len(idx)*np.eye(len(idx))
        rhs = (a.T*w)@responses
        def penalty(left,right):
            delta = (z[:,left]-z[:,right]).reshape(-1,len(idx))
            change = (p[:,left]-p[:,right]).reshape(-1)
            scale = len(x)/len(delta)
            return scale*(delta.T@delta),-scale*(delta.T@change)[:,None]
        mic,dm = penalty([1],[0])
        tract,dt = penalty([6,7],[2])
        pitch,df = penalty([3,4],[2])
        # Do not train on fixed160 or the external EARS shifts.
        for strength in STRENGTH:
            h = gram+2*mic+.25*tract+strength*pitch
            b = rhs+2*dm+.25*dt+strength*df
            beta = solve(h,b,assume_a='pos')
            for j,mode in enumerate(['anchor','error']):
                key = f'{view}-{strength:g}-{mode}'
                models[key] = (idx,mu,sd,beta[:,j])
    return models


def apply(x,models):
    return {k:(((x[...,idx]-mu)/sd).clip(-4,4)@beta).clip(-.45,.45)
            for k,(idx,mu,sd,beta) in models.items()}


def protect(p,d,guard):
    if guard=='free':
        return (p+d).clip(1,7)
    low = expit((3.85-p)/.13)
    # Smooth attenuator based on a single audio estimate. No true labels or pair information.
    v = d-low*np.maximum(0,d)
    if guard=='edges':
        v -= expit((p-4.45)/.15)*np.minimum(0,d)
    if guard=='light-offset':
        v -= .06*low
    return (p+v).clip(1,7)


def generate():
    verify()
    data = development()
    targets = cache(ROOT/'anchors.npz')
    from time49 import OLD
    stack = cache(OLD/'stack.npz')
    y = data['y']
    x = np.concatenate([data['x'],data['pulse']],axis=-1)
    assert np.isfinite(x).all()
    np.testing.assert_array_equal(targets['blocks'],data['blocks'])
    values = {}
    for r,group in enumerate(data['blocks']):
        for k in range(5):
            test = group==k
            assert test.sum()==25
            inner = stack['inner'][r,k,~test].mean(-1,dtype=float)
            fitted = regress(x[~test],y[~test],targets['p'][r,k,~test],inner)
            for key,correction in apply(x[test],fitted).items():
                values.setdefault(key,np.full((10,125,8),np.nan))[r,test] = correction
        print('Matched folds',r+1,flush=True)
    ref = targets['reference']
    np.testing.assert_allclose(ref.mean(0),data['base'],atol=2.e-6)
    assert np.isfinite(list(values.values())).all()
    np.savez(ROOT/'corrections.npz',base=ref,**values)
    # This fit serves only previously separate corpora and never scores the 125 training readers.
    from replay49 import evaluate
    from time49 import predict
    b = predict(x[...,:530].reshape(-1,530)).reshape(len(x),8,-1)
    p = evaluate(b,data['pulse'],x[...,0],data['seconds'][:,None])[...,-1]
    fits = regress(x,y,p,stack['outer'][:,:,:2].mean((0,3),dtype=float))
    arrays = {key+'_'+str(i):u for key,row in fits.items() for i,u in enumerate(row)}
    np.savez(ROOT/'models.npz',**arrays)


def saved():
    f = cache(ROOT/'models.npz')
    return {k[:-2]:tuple(f[k[:-2]+'_'+str(i)] for i in range(4)) for k in f if k.endswith('_0')}


if __name__=='__main__':
    generate()
