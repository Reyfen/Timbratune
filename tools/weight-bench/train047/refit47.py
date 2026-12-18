"""Retrain the previous four-expert reference and its general (0.4.4-style) arm.
Use exactly the same 125 eligible speakers and outer folds as the continuous grid.
"""
import numpy as np
import torch
from common import weights
from networks import fit
from frozen46 import gram,coefficients
from panel47 import inputs,OUT,FOLDS,ALL,IX,KEEP,REMOVED,R,N,K,REPLAY,split,MODELS,save


def run():
    torch.set_num_threads(1)
    data = inputs(False)
    with np.load(FOLDS) as raw:
        g,routes = raw['blocks'],raw['routes']
    x,h = data['a'],data['h']
    results = np.full((2,R,N,52),np.nan)
    final = np.full((2,len(REPLAY)),np.nan)
    y = (data['y'][KEEP]-1)/6
    long = data['seconds'][KEEP]>=10
    assert np.isfinite(y).all()
    full = list(enumerate(split(g)))
    for rep in range(R+1):
        chosen = [(n,args) for n,args in full if args[0]==(rep if rep<R else -1) and args[2]<0]
        masks = np.array([np.isin(KEEP,args[3]) for _,args in chosen])
        assert masks.shape==((K if rep<R else 1),125)
        for arm,cols in enumerate(MODELS.values()):
            rows = IX[KEEP][:,cols].ravel()
            train = masks.repeat(2,axis=1)
            _,harmonic = fit(h[rows],y.repeat(2),long.repeat(2),train,'cpu',extra=h)
            for i,(n,(r,k,l,tr,te)) in enumerate(chosen):
                assert np.array_equal(KEEP[masks[i]],tr) and not np.isin(REMOVED,tr).any()
                assert not np.intersect1d(te,ALL[tr]).size
                use = routes[n,te]==arm
                if arm>0 and not use.any():
                    continue
                z = x[rows[train[i]]]
                mu,sd = z.mean(0),z.std(0).clip(.01)
                z = ((z-mu)/sd).clip(-5.,5.)
                targets = y[masks[i]].repeat(2)
                w = weights(targets,long[masks[i]].repeat(2))
                s = np.diag(w+2.)
                ids = np.arange(len(w))
                s[ids,ids^1] = -2.
                coef = coefficients(gram(z,z),s,targets)
                p = coef[0]+gram(((x[te]-mu)/sd).clip(-5,5),z)@coef[1:]
                scores = 1+3*(p+harmonic[i,te])
                if r<0:
                    if arm==0:
                        final[0] = scores
                    final[1,use] = scores[use]
                else:
                    test = np.flatnonzero(g[r]==k)
                    if arm==0:
                        results[0,r,test] = scores.reshape(len(test),52)
                    rr,cc = np.nonzero(use.reshape(-1,52))
                    results[1,r,test[rr],cc] = scores[use]
        print('Completed reference',rep+1,flush=True)
    assert np.isfinite(results[:,:,KEEP]).all() and np.isnan(results[:,:,REMOVED]).all()
    assert np.isfinite(final).all()
    save(OUT/'previous.npz',outer=results[:,:,KEEP],replay=final,train=KEEP)


if __name__=='__main__':
    run()
