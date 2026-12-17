"""Teach nuisance directions on separate control speakers; retain an untouched half per fit."""
import time
import numpy as np
from common import speech,features,kernel,weights
from grid import ROOT,OUT,save
from assess import metrics
from stress import read
from acoustic_test import shifts
import pandas as pd

GOALS = {'free':{},'pitch':{6:1,7:1},'channel':{2:1,3:1,4:1},'text':{1:1},
         'moderate':{1:.3,2:1.,3:1.,4:1.,6:.5,7:.5},
         'strong':{1:2.,2:3.,3:3.,4:3.,6:3.,7:3.}}


def prepare():
    f,y,_,long,group = speech()
    c = features('controls')
    stress = np.load(OUT/'weight043/matrix.npz')['stress']
    c.update(aux=stress[:,:22],mel=stress[:,22:182],cam=stress[:,182:374])
    a = {key:np.vstack([f[key],c[key]]) for key in ['aux','mel','cam','reduced']}
    from grid import inputs
    x,_ = inputs('weight')
    views = np.vstack([x.reshape(260,*x.shape[2:]),read('weight','controls')]).astype(float)
    for name,i in [('own',1),('normalized',2)]:
        a[name] = views[:,[72*i+62,72*i+69]].reshape(len(views),-1)
    return a,y,long,group


def solve(gram,train,test,control,y,w,goal):
    # All real and counterfactual contrasts are additional zero targets.
    n = len(train)
    rows = [gram[train]]
    pairs = []
    for case,strength in goal.items():
        a = 260+control*10+case
        b = 260+control*10+(5 if case in [6,7] else 0)
        pairs.append((a,b,np.sqrt(strength)))
        rows.append((gram[a]-gram[b])*np.sqrt(strength))
    base = np.vstack(rows)
    lhs = np.column_stack([base[:,train],*[(base[:,a]-base[:,b])*s for a,b,s in pairs]])
    # Inverse of the paired microphone block. Same as 0.4.3.
    d = np.arange(n)
    c = 2./(w*(w+4.))
    lhs[d,d] += 1.5*(1./w-c)
    lhs[d,d^1] += 1.5*c
    lhs[np.arange(n,len(lhs)),np.arange(n,len(lhs))] += 1.5
    rhs = np.zeros((len(lhs),2))
    rhs[:n] = np.column_stack([y[train],np.ones(n)])
    coef = np.linalg.solve(lhs,rhs)
    offset = coef[:n,0].sum()/coef[:n,1].sum()
    return offset+base[:,test].T@(coef[:,0]-offset*coef[:,1])


def main():
    a,y,long,group = prepare()
    rng = np.random.default_rng(43300)
    start = time.monotonic()
    curves = {}
    seen = np.zeros(630)
    for rep in range(10):
        fold = (group if rep==0 else rng.permutation(np.arange(130)%5)).repeat(2)
        for k in range(5):
            tr,te = np.flatnonzero(fold!=k),np.flatnonzero(fold==k)
            parts = {key:kernel(x,tr) for key,x in a.items()}
            ref = (parts['aux']+parts['mel']+parts['cam'])/3
            views = dict(acoustic=ref,source=.60*ref+.20*parts['reduced']+.20*parts['own'],
                         adaptive=.60*ref+.20*parts['own']+.20*parts['normalized'])
            w = weights(y[tr//2],long[tr//2])
            for half in range(2):
                learn = np.flatnonzero(np.arange(37)%2==half)
                test = np.r_[te,260+np.flatnonzero((np.arange(370)//10)%2!=half)]
                assert not np.intersect1d((test[test>=260]-260)//10,learn).size
                seen[test] += 1
                for name,gram in views.items():
                    for why,goal in GOALS.items():
                        scores = solve(gram,tr,test,learn,y.repeat(2),w,goal)
                        curves.setdefault(name+'_'+why,np.zeros(630))[test] += scores
        print(rep+1,round(time.monotonic()-start,1),flush=True)
    assert (seen[:260]==20).all() and (seen[260:]==50).all()
    scores = {k:v/seen for k,v in curves.items()}
    prev = np.load(OUT/'weight044/repeated.npz')
    np.testing.assert_allclose(scores['acoustic_free'][:260],prev['043'],atol=2.e-6)
    save(ROOT/'invariance.npz',**scores)
    stress = pd.DataFrame([dict(name=k,**shifts(v[260:])) for k,v in scores.items()])
    orig = np.stack([v[:260] for v in scores.values()])
    blended = (orig+prev['reduced'])/2
    table = []
    for label,v in [('kernel',orig),('plus_harmonics',blended)]:
        m = metrics(1+6*v.reshape(-1,130,2),1+6*y,'weight')
        m.insert(0,'name',list(scores))
        if label=='kernel':
            m = m.merge(stress,on='name')
        table.append(m.assign(branch=label))
    result = pd.concat(table,ignore_index=True)
    result.to_csv(ROOT/'invariance.csv',index=False)
    print(result[['branch','name','o_correct','s_correct','o_light','s_light',
                  'o_false_light','s_false_light','o_mae','s_mae','low','high','close']].round(3).to_string(index=False))


if __name__=='__main__':
    main()
