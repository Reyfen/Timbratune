"""Cross the train and test treatments within a target, keeping feature meanings fixed."""
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import time
import numpy as np
import pandas as pd
from grid import ROOT,TARGETS,GRID,inputs,folds,save,BANDS
from classical import masks,ridge_fit,SPLITS
from assess import metrics,weight_info


def coefficients(x,y,train):
    # Return coefficients on the original feature scale. The standardizer
    # sees the training treatment on training speakers only.
    a = x[train]
    mu = a.mean(0)
    scale = a.std(0).clip(.01)
    avg = y[train].mean()
    w = ridge_fit((a-mu)/scale,y[train]-avg,1.)/scale
    return np.r_[w,avg-w@mu]


def risk(p,y,target):
    # p: recordings x mics x test treatments x training treatments.
    s = np.mean(abs(p-y[:,None,None,None]),axis=(0,1))
    s += .1*abs(p[:,0]-p[:,1]).mean(0)
    if target=='weight':
        delta = abs(np.digitize(p,BANDS)-np.digitize(y,BANDS)[:,None,None,None])
        s += .8*(delta>0).mean((0,1))+3*(delta>1).mean((0,1))
        s += .8*np.mean([(delta[np.digitize(y,BANDS)==k]>0).mean((0,1)) for k in range(3)],axis=0)
    return s


def run(target):
    x,y = inputs(target)
    n,m,d = len(y),x.shape[2],x.shape[3]
    xx = x.reshape(-1,m,d).astype(float)
    group = folds(target)
    dest = ROOT/'asymmetric'/f'{target}.npz'
    if not dest.exists():
        a = masks(group.repeat(2))
        coefs = np.stack([np.stack([coefficients(xx[:,j],y.repeat(2),t) for j in range(m)])
                          for t in a])
        costs = np.zeros((5,m,m))
        mae = np.zeros((2,m,m))
        correct = np.zeros_like(mae)
        # Rows are test transformations and columns training transformations.
        # Chunk the test axis to bound working memory on the contact corpus.
        width = max(3,min(40,int(2.e6/(n*2*m))))
        for start in range(0,m,width):
            ids = slice(start,min(m,start+width))
            query = x[:,:,ids]
            for k in range(5):
                tr,te = group!=k,group==k
                p = np.empty((*query.shape[:3],m),np.float32)
                for j in range(5):
                    pos = SPLITS.index(tuple(sorted((k,j)))) if k!=j else k
                    use = group==j
                    w = coefs[pos].astype(np.float32)
                    flat = query[use].reshape(-1,d)
                    r = flat@w[:,:-1].T+w[:,-1]
                    p[use] = r.reshape(use.sum(),2,-1,m)
                costs[k,ids] = risk(p[tr],y[tr],target)
                mae[:,ids] += np.sum(abs(p[te]-y[te,None,None,None]),0)/n
                if target=='weight':
                    correct[:,ids] += np.sum(np.digitize(p[te],BANDS)==
                                              np.digitize(y[te],BANDS)[:,None,None,None],0)
        save(dest,costs=costs,mae=mae,correct=correct,coefs=coefs)
    with np.load(dest) as f:
        costs,coefs = f['costs'],f['coefs']
        assert np.isfinite(costs).all() and np.isfinite(f['mae']).all()
    table = []
    predictions = {}
    for k,c in enumerate(costs):
        te = group==k
        for match in [True,False]:
            filtered = np.where(np.eye(m,dtype=bool)==match,c,np.inf)
            ranking = np.argsort(filtered.ravel())[:25]
            i,j = np.unravel_index(ranking,c.shape)
            p = np.einsum('nmid,id->nmi',x[te][:,:,i],coefs[k,j,:-1])+coefs[k,j,-1]
            for count in (1,25):
                name = ('matched' if match else 'crossed')+str(count)
                predictions.setdefault(name,np.zeros((n,2)))[te] = p[:,:,:count].mean(2)
            for ii,jj in zip(i,j):
                table.append(dict(target=target,fold=k,matched=match,train=jj,test=ii,cost=c[ii,jj]))
    pd.DataFrame(table).to_csv(ROOT/f'{target}-asymmetric-choices.csv',index=False)
    report = metrics(np.stack(list(predictions.values())),y,target)
    report.insert(0,'method',list(predictions))
    report.insert(0,'target',target)
    report.to_csv(ROOT/f'{target}-asymmetric.csv',index=False)
    return target,m*m


if __name__=='__main__':
    start = time.monotonic()
    with ProcessPoolExecutor(2) as pool:
        for name,cells in pool.map(run,TARGETS):
            print(name,cells,round(time.monotonic()-start,1),flush=True)
