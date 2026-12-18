"""Separate changes to the task from changes to the decision rule. No refitting the six tables."""
from itertools import combinations
import numpy as np
import pandas as pd
from matrix46 import CUT,LEGACY,ROOT,DEST,load

OLD = '0.3.2'
CPU = '0.4.4 CPU'
CURRENT = '0.4.6'
METHODS = ['fixed','light_only','light_double','five','balanced']
NAMES = ['very_light_edge','light_edge','heavy_edge','very_heavy_edge']


def alpha(v):
    return 1-v.var(1,ddof=1).mean()/v.var(ddof=1)


def clusters(y):
    # Global least-squares contiguous partition. Never split equal vote means.
    x = np.unique(y)
    candidates = np.array(list(combinations(range(1,len(x)),4)))
    pos = np.searchsorted(np.sort(y),x)
    start = np.c_[np.zeros(len(candidates),int),pos[candidates]]
    end = np.c_[pos[candidates],np.full(len(candidates),len(y))]
    total = np.r_[0,np.cumsum(sorted(y))]
    sse = np.sum(y*y)-(((total[end]-total[start])**2)/(end-start)).sum(1)
    sse[(end-start).min(1)<3] = np.inf
    assert np.isfinite(sse).any()
    best = candidates[sse.argmin()]
    return .5*(x[best-1]+x[best])


def learn(x,y,base,mode):
    """Minimize empirical loss at ordered score gaps, keeping ties close to the old cuts."""
    if mode=='fixed':
        return base
    order = np.argsort(x)
    x,y = x[order],y[order]
    z = np.unique(x)
    cuts = np.unique(np.r_[base,(z[1:]+z[:-1])*.5])
    pos = np.searchsorted(x,cuts)
    if mode.startswith('light'):
        light = y<2
        w = 2 if mode=='light_double' else 1
        cost = np.r_[0,np.cumsum(np.where(light,-w,1))][pos].astype(float)
        cost[(cuts<=base[0])|(cuts>=base[2])] = np.inf
        out = base.copy()
        out[1] = cuts[np.argmin(cost+1.e-8*(cuts-base[1])**2)]
        return out
    # Loss = constant + sum over boundaries of prefix loss changes.
    weights = 1/np.bincount(y)[y] if mode=='balanced' else np.ones(len(x))
    penalty = (y[:,None]!=np.arange(5))*weights[:,None]
    prefix = np.vstack([np.zeros((1,5)),penalty.cumsum(0)])
    cost = -np.diff(prefix[pos],axis=1)+1.e-9*(cuts[:,None]-base)**2
    back = []
    best = cost[:,0]
    for j in range(1,4):
        ix = np.maximum.accumulate(np.where(best==np.minimum.accumulate(best),np.arange(len(cuts)),0))
        prev = np.r_[0,ix[:-1]]
        best = cost[:,j]+best[prev]
        best[0] = np.inf
        back.append(prev)
    indices = [best.argmin()]
    for prev in reversed(back):
        indices.append(prev[indices[-1]])
    out = cuts[indices[::-1]]
    assert (np.diff(out)>0).all()
    return out


def nested(r):
    with np.load(ROOT/f'certainty/{r}.npz') as q, np.load(ROOT/f'fusion/{r}.npz') as f:
        group = q['group']
        assert np.array_equal(group.repeat(2),f['group'])
        a,b = q['values'][:,:,:2,0],f['044'].reshape(6,130,2)
        for k in range(5):
            for x in [a,b]:
                assert np.isfinite(x[0]).all()
                assert np.isnan(x[k+1,group==k]).all()
                assert np.isfinite(x[k+1,group!=k]).all()
        return group,{CURRENT:a,CPU:b}


def classify(v,c):
    return (v[...,None]>=c).sum(-1)


def stats(t,p,ok,long):
    mapping = np.array([0,0,1,2,2])
    a,b = mapping[t],mapping[p]
    n = len(t)
    return dict(n=n,invalid=(~ok).sum(),exact=((t==p)&ok).sum(),broad=((a==b)&ok).sum(),
          light=((a==0)&(b==0)&ok).sum(),target_light=(a==0).sum(),false_light=((a!=0)&(b==0)&ok).sum(),
          heavy=((a==2)&(b==2)&ok).sum(),extreme_light=((t==0)&(p==0)&ok).sum(),
          medium=((a==1)&(b==1)&ok).sum(),long_right=((a==b)&ok&long).sum(),
          long_light=((a==0)&(b==0)&ok&long).sum(),reversed=((abs(a-b)==2)&ok).sum(),
          two_or_more=((abs(t-p)>=2)&ok).sum(),
          macro=np.mean([((t==p)&ok)[t==j].mean() for j in np.unique(t)]))


def run():
    assert (DEST/'interventions.csv').exists()
    votes,scores = load()
    y = votes.mean(1)
    truth = classify(y,CUT)
    long = pd.read_csv(DEST/'readings.csv').query('path==0').seconds.values>=10
    print('Interval alpha',alpha(votes),'binary light',alpha((votes<=3).astype(float)))
    pred,rows,outputs = {},[],[]
    anchors = []
    for r in range(10):
        group,z = nested(r)
        z[OLD] = np.broadcast_to(scores[OLD],(6,130,2))
        anchor = np.empty((len(y),4))
        for k in range(5):
            tr,te = group!=k,group==k
            anchor[te] = clusters(y[tr])
            rows.append(dict(rep=r,fold=k,model='votes',method='clusters',**dict(zip(NAMES,anchor[te][0]))))
            for model,p in z.items():
                base = LEGACY if model==OLD else CUT
                x = p[1+k,tr].ravel()
                labels = truth[tr].repeat(2)
                use = (x>=0)&(x<20)&np.isfinite(x)
                for mode in METHODS:
                    cuts = learn(x[use],labels[use],base,mode)
                    rows.append(dict(rep=r,fold=k,model=model,method=mode,**dict(zip(NAMES,cuts))))
                    pred.setdefault((model,mode),np.full((10,130,4),np.nan))[r,te] = cuts
        anchors.append(anchor)
        outputs.append({m:v[0] for m,v in z.items()})
    pd.DataFrame(rows).to_csv(DEST/'boundaries.csv',index=False)
    anchors = np.stack(anchors)
    table,shift = [],[]
    rng = np.random.default_rng(10891)
    boot = rng.integers(0,130,size=(10000,130))
    for model in [CURRENT,CPU,OLD]:
        x = np.stack([r[model] for r in outputs])
        if model!=CPU:
            np.testing.assert_allclose(x.mean(0),scores[model],atol=.00005)
        else:
            np.testing.assert_allclose(x.mean(0),np.load(ROOT/'measured-scores.npz')['prior'][:,:2],atol=.00005)
        for j in range(2):
            for r in [*range(10),-1]:
                combine = lambda arr:arr.mean(0) if r<0 else arr[r]
                score = combine(x)[:,j]
                ok = (score>=0)&(score<20)&np.isfinite(score)
                for mode in METHODS:
                    c = combine(pred[model,mode])
                    assert np.isfinite(c).all() and (np.diff(c,axis=1)>0).all()
                    p = classify(score,c)
                    right = (p==truth)&ok
                    if mode=='fixed':
                        fixed = right
                    gain = right.astype(int)-fixed.astype(int)
                    lo,hi = np.quantile(gain[boot].sum(1),[.025,.975]) if r<0 else (np.nan,np.nan)
                    table.append(dict(model=model,path=j,rep=r,method=mode,
                                 **stats(truth,p,ok,long),gained=(gain>0).sum(),lost=(gain<0).sum(),lo=lo,hi=hi))
                if model==CURRENT:
                    c = combine(anchors)
                    target = classify(y,c)
                    shift.append(dict(path=j,rep=r,changed=(target!=truth).sum(),
                                 **{f'class{k}':(target==k).sum() for k in range(5)},
                                 **stats(target,classify(score,c),ok,long)))
    pd.DataFrame(shift).to_csv(DEST/'redefined-labels.csv',index=False)
    out = pd.DataFrame(table)
    out.to_csv(DEST/'decisions.csv',index=False)
    print(out.query('rep==-1').drop(columns=['rep','n','target_light','invalid']).round(3).to_string(index=False))
    print(pd.DataFrame(shift).query('rep==-1').to_string(index=False))


if __name__=='__main__':
    run()
