"""Calibrate error intervals on completely different speakers from the fit and evaluation."""
import numpy as np
import pandas as pd
from grid import BANDS,ROOT,population,save

LEVELS = [.70,.80,.90,.95]


def quantile(scores,alpha):
    i = int(np.ceil((len(scores)+1)*alpha))
    if i>len(scores):
        return np.full_like(scores[0],np.inf)
    return np.sort(scores,axis=0)[i-1]


def margins(pred,label):
    lower = np.array([1.,*BANDS])[label]
    upper = np.array([*BANDS,7.])[label]
    return np.maximum(0.,np.maximum(lower-pred,pred-upper))


def group_arrays(raw,name,k,j):
    # The pair of folds {k,j} used one fitted model. The packed layout holds its
    # predictions for j in row k+1 and vice versa. No score uses the full-fit row.
    pair = raw[name].reshape(6,-1,2)
    g = raw['group'][::2]
    assert np.isnan(pair[k+1,g==k]).all() and np.isnan(pair[j+1,g==j]).all()
    return pair[k+1,g==j],pair[j+1,g==k]


def run():
    y = population('weight').weight.to_numpy()
    bands = np.digitize(y,BANDS)
    results = []
    first = {}
    for rep in range(10):
        with np.load(ROOT/f'fusion/{rep}.npz') as raw:
            g = raw['group'][::2]
            for k in range(5):
                j = (k+1)%5
                train = ~np.isin(g,[k,j])
                cal,te = (g==j),(g==k)
                assert (train.astype(int)+cal+te==1).all()
                a,b = group_arrays(raw,'044',k,j)
                h,q = group_arrays(raw,'harmonics',k,j)
                c,d = group_arrays(raw,'043',k,j)
                np.testing.assert_allclose(2*a,h+c,atol=.00002)
                np.testing.assert_allclose(2*b,q+d,atol=.00002)
                for scale,u,v in [('flat',np.ones_like(a),np.ones_like(b)),
                                  ('disagreement',1+abs(h-c),1+abs(q-d))]:
                    for target,loss in [('points',abs(a-y[cal,None])),('band',margins(a,bands[cal,None]))]:
                        for channel,score in [('separate',loss/u),('both',(loss/u).max(1,keepdims=True))]:
                            for level in LEVELS:
                                radius = quantile(score,level)*v
                                lo,hi = (b-radius).clip(1,7),(b+radius).clip(1,7)
                                left = np.digitize(lo,BANDS,right=True)
                                right = np.digitize(hi,BANDS)
                                ok = (left<=bands[te,None])&(bands[te,None]<=right)
                                contains = (lo<=y[te,None])&(hi>=y[te,None])
                                hit = contains if target=='points' else ok
                                if rep==0 and scale=='flat' and channel=='separate' and target=='points':
                                    first.setdefault(str(level),np.zeros((len(y),2,3)))[te] = np.stack([lo,b,hi],-1)
                                for mic in range(2):
                                    single = (left==right)[:,mic]
                                    results.append(dict(rep=rep,fold=k,mic=mic,target=target,level=level,scale=scale,
                                        channel=channel,n=te.sum(),covered=hit[:,mic].sum(),
                                        simultaneous=hit.all(1).sum(),single=single.sum(),
                                        single_right=(single&ok[:,mic]).sum(),single_light=(single&(left[:,mic]==0)).sum(),
                                        triple=((right-left)[:,mic]==2).sum(),radius=radius[:,mic].mean(),
                                        mae=abs(y[te]-b[:,mic]).mean()))
    save(ROOT/'intervals-first.npz',**first)
    groups = ['rep','mic','target','level','scale','channel']
    fields = ['n','covered','simultaneous','single','single_right','single_light','triple']
    df = pd.DataFrame(results)
    means = df.groupby(groups)[['radius','mae']].mean()
    summary = df.groupby(groups)[fields].sum().join(means).reset_index()
    assert summary.n.eq(len(y)).all()
    summary.to_csv(ROOT/'intervals.csv',index=False)
    avg = summary.groupby(groups[1:])[fields+['radius','mae']].mean().reset_index()
    avg.to_csv(ROOT/'intervals-mean.csv',index=False)
    print(avg.query("channel=='separate' and scale=='flat'").round(3).to_string(index=False))


if __name__=='__main__':
    run()
