"""Replay each direct listener contrast only in repeats holding out both endpoints together."""
import numpy as np
import pandas as pd
from hybrid049 import read,ROOT,fit,apply,candidates,PATH
from expert049 import train,infer,fuse
from correct049 import combine
from adapt049 import adapt


def direct():
    d = read('dev')
    rounds = read('rounds')
    x,y,v = d['x'],d['y'],d['old']
    ref = rounds.pop('adjusted')
    runs = {'release':np.broadcast_to(v[:,:2],(10,125,2))}
    for r,group in enumerate(d['blocks']):
        for k in range(5):
            test = group==k
            a = x[test,:2]
            b = ref[r,test,:2]
            old = v[test,:2]
            z = apply(a,fit(x[~test],v[~test]))
            h = infer(a,train(x[~test],v[~test],y[~test]))
            q = {name:u[r,test,:2] for name,u in rounds.items()}
            values = candidates(b,old,z)|fuse(b,h)|combine(b,q)
            values.update(adapt(values))
            for name,p in values.items():
                runs.setdefault(name,np.full((10,125,2),np.nan))[r,test] = p
    names = list(runs)
    scores = np.stack(list(runs.values()),axis=-1)
    assert np.isfinite(scores).all()
    # The decision uses the average among all eligible common folds for a given unordered pair.
    i,j = np.where(y[:,None]-y[None,:]>=1)
    valid = d['blocks'][:,i]==d['blocks'][:,j]
    count = valid.sum(0)
    eligible = count>0
    delta = np.zeros((len(i),2,len(names)))
    for r,both in enumerate(valid):
        delta[both] += scores[r,i[both]]-scores[r,j[both]]
    delta /= count.clip(1)[:,None,None]
    gap = 12*(x[i,0,0]-x[j,0,0])
    rows = []
    for key,mask in [('all',gap==gap),('opposed',gap>2),('near',abs(gap)<=2),('aligned',gap<-2),
                     ('light-opposed',(gap>2)&(y[j]<3.4)),('both-long',(d['seconds'][i]>=10)&(d['seconds'][j]>=10)),
                     ('long-opposed',(gap>2)&(d['seconds'][i]>=10)&(d['seconds'][j]>=10))]:
        use = mask&eligible
        a,b = delta[use,0]>0,delta[use,1]>0
        both = a&b
        flip = a!=b
        q = pd.DataFrame(dict(model=names,subset=key,total=mask.sum(),n=use.sum(),
                              speakers=len(np.unique(np.r_[i[use],j[use]])),
                              original=a.sum(0),simulated=b.sum(0),both=both.sum(0),flips=flip.sum(0),
                              win=(both&~both[:,1:2]).sum(0),loss=(~both&both[:,1:2]).sum(0),
                              ties=(delta[use]==0).sum((0,1))))
        rows.append(q)
    np.savez(ROOT/'heldout-pairs.npz',i=i,j=j,gap=gap,eligible=eligible,delta=delta,names=names)
    pd.concat(rows).to_csv(ROOT/'direct.csv',index=False)
    print('Direct pair checks',len(names),len(i),eligible.sum())


if __name__=='__main__':
    direct()
