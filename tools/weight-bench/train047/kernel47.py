"""Retrain the acoustic branch for each continuous objective with channel pairing."""
from argparse import ArgumentParser
import time
import numpy as np
from scipy.optimize import minimize
from scipy.linalg import solve_triangular
from data47 import D,IX,EXT,N,M,MODELS,TAGS,features,save
from frozen46 import gram
from loss47 import point,trial_weights,COSTS


def matrix(x,z):
    if x.shape[1]==374:
        return gram(x,z)
    q = x@z.T/x.shape[1]
    return .7*q+.3*np.exp(q-.5*((x*x).mean(1)[:,None]+(z*z).mean(1)))


def fit(x,t,y,weight,keys,reg=1.5,pair=2.):
    # Cholesky basis allows all the convex costs to share the same kernel features.
    mu,sd = x.mean(0),x.std(0).clip(.01)
    x,t = [((q-mu)/sd).clip(-5,5) for q in [x,t]]
    L = np.linalg.cholesky(matrix(x,x)+np.eye(len(x))*1.e-7)
    T = solve_triangular(L,matrix(t,x).T,lower=True).T
    target = np.repeat(y,2)
    wt = weight.repeat(2)
    def predict(par):
        return par[0]+T@par[1:]
    def f(par,key):
        pred = par[0]+L@par[1:]
        value,grad = point(pred,target,key,True)
        cost = wt@value+.5*reg*(par[1:]@par[1:])
        grad *= wt
        gap = pred[::2]-pred[1::2]
        cost += .5*pair*(gap@gap)
        grad[::2] += pair*gap
        grad[1::2] -= pair*gap
        return cost,np.r_[grad.sum(),L.T@grad+reg*par[1:]]
    p0 = np.r_[y.mean(),np.zeros(len(x))]
    output = []
    for key in keys:
        best = minimize(f,p0,args=(key,),jac=True,method='L-BFGS-B',
                        options={'ftol':1.e-9,'gtol':1.e-6,'maxiter':250})
        if not best.success:
            raise RuntimeError((key,best.message))
        output.append(predict(best.x))
    return np.array(output).clip(1,7)


def splits(base,single=False):
    for r,group in enumerate(base['group']):
        for k in range(5):
            tr = group!=k
            test = IX[~tr].ravel()
            assert not np.intersect1d(test//M,np.flatnonzero(tr)).size
            yield r,k,tr,test,(base['routes'][r,test] if not single else np.zeros(len(test),int))
    yield 0,5,np.ones(N,bool),EXT,(base['routes'][0,EXT] if not single else np.zeros(len(EXT),int))


def base_data():
    with np.load(D/'base.npz') as v:
        raw = dict(v)
    import pandas as pd
    from matrix46 import DEST
    df = pd.read_csv(DEST/'readings.csv').query('path==0')
    raw['seconds'] = df.seconds.to_numpy()
    np.testing.assert_array_equal(raw['y'],df.ref.values)
    return raw


def run(name,rule,keys,reg,pair,single):
    t = time.monotonic()
    base = base_data()
    x = features(name,base)
    dest = D/(
        f'k-{name}-{rule}-{reg:g}-{pair:g}'+('-plain' if single else '')+'.npz')
    out = np.full((len(keys),10,len(x)),np.nan)
    for r,k,tr,test,route in splits(base,single):
        y = base['y'][tr]
        weights = trial_weights(y,base['seconds'][tr],rule)
        for i,tag in enumerate(TAGS):
            te = test[route==i]
            if not len(te):
                continue
            inputs = IX[tr][:,MODELS[tag]].ravel()
            out[:,r,te] = fit(x[inputs],x[te],y,weights,keys,reg,pair)
        if k==4:
            print(name,rule,r+1,round(time.monotonic()-t,1),flush=True)
    out = np.concatenate([out[:,:,IX.ravel()],np.tile(out[:,0:1,EXT],(1,10,1))],axis=2)
    assert np.isfinite(out).all()
    save(dest,keys=keys,pred=out.astype('f'))
    print(dest.name,out.shape)


if __name__=='__main__':
    p = ArgumentParser()
    p.add_argument('--name',default='a')
    p.add_argument('--rule',default='ordinary')
    p.add_argument('--keys',nargs='+',default=list(COSTS))
    p.add_argument('--reg',type=float,default=1.5)
    p.add_argument('--pair',type=float,default=2.)
    p.add_argument('--plain',action='store_true')
    a = p.parse_args()
    run(a.name,a.rule,a.keys,a.reg,a.pair,a.plain)
