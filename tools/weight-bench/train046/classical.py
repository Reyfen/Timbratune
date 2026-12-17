"""Cross-fit every treatment. Cache one outer and five inner predictions per row."""
from itertools import combinations
from concurrent.futures import ProcessPoolExecutor
import argparse
import time

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from grid import ROOT,TARGETS,GRID,inputs,folds,save,population

SPLITS = [(i,) for i in range(5)]+list(combinations(range(5),2))
ALGORITHMS = ['rule','ridge','kernel','boost']


def masks(group):
    return np.array([~np.isin(group,s) for s in SPLITS])


def pack(preds,group):
    # The pair {i,j} is used both for validation on j inside i and vice versa.
    out = np.full((6,len(group)),np.nan,np.float32)
    for v,s in zip(preds,SPLITS):
        if len(s)==1:
            out[0,group==s[0]] = v[group==s[0]]
        else:
            i,j = s
            out[i+1,group==j] = v[group==j]
            out[j+1,group==i] = v[group==i]
    assert np.isfinite(out[0]).all()
    assert np.array_equal(np.isnan(out[1:]),group[None]==np.arange(5)[:,None])
    return out


def rule(x,y):
    # Only a unit conversion. Keep the uncalibrated fixed rule as a separate comparator.
    z = x-x.mean()
    slope = max(0.,np.mean((y-y.mean())*z)/max(1.e-10,z.var()))
    return slope,y.mean()-slope*x.mean()


def ridge_fit(z,y,alpha):
    return np.linalg.solve(z.T@z+np.eye(z.shape[1])*len(y)*alpha,z.T@y)


def classical(x,y,train,seed=4617,tree=True):
    a,b = rule(x[train,0],y[train])
    mean = y[train].mean()
    z = ((x-x[train].mean(0))/x[train].std(0).clip(.0001)).clip(-4,4)
    t = y[train]-mean
    r = z@ridge_fit(z[train],t,1.)+mean
    # Fixed random Fourier features approximate a Gaussian kernel.
    rng = np.random.default_rng(seed)
    q = z@rng.normal(size=(z.shape[1],96))/np.sqrt(z.shape[1])
    phi = np.column_stack([np.cos(q),np.sin(q)])
    phi -= phi[train].mean(0)
    k = phi@ridge_fit(phi[train],t,.22)+mean
    out = dict(rule=a*x[:,0]+b,ridge=r,kernel=k)
    if tree:
        model = HistGradientBoostingRegressor(max_iter=32,max_leaf_nodes=7,learning_rate=.09,
                       l2_regularization=1.,max_bins=31,early_stopping=False,random_state=seed)
        out['boost'] = model.fit(z[train],y[train]).predict(z)
    return out


def worker(args):
    target,i,x,y,group = args
    path = ROOT/'classic'/target/f'{i}.npz'
    preds = [classical(x,y,tr) for tr in masks(group)]
    save(path,**{k:pack([v[k] for v in preds],group) for k in ALGORITHMS})
    return i


def ready(target):
    folder = ROOT/'inputs'/dict(weight='libri',impression='libri',breath='pvqd',
                                 size='vtr',contact='ptdb')[target]
    return len(list(folder.glob('*.npz')))==len(population(target))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=5)
    parser.add_argument('--targets',nargs='+',default=['weight','impression','breath','size','contact'])
    args = parser.parse_args()
    start = time.monotonic()
    with ProcessPoolExecutor(args.workers) as pool:
        for target in args.targets:
            if not ready(target):
                raise ValueError(f'Prepare {target} first')
            x,y = inputs(target)
            group = folds(target).repeat(2)
            tasks = ((target,i,x[:,:,i].reshape(len(group),-1).astype(float),y.repeat(2),group)
                     for i in range(len(GRID[target])) if not (ROOT/'classic'/target/f'{i}.npz').exists())
            for j,i in enumerate(pool.map(worker,tasks),1):
                if j%10==0 or j==1:
                    print(target,i,'elapsed',round(time.monotonic()-start,1),flush=True)
            print(target,'complete',round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    main()
