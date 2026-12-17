"""What remains on real speech when common shortcuts conflict with a listener judgment?"""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from grid import ROOT,PRIOR,OUT,BANDS,population,save
from assess import metrics,weight_info
from common import speech,kernel,ridge,weights


def run():
    x,y,_,long,g = speech()
    truth = 1+y*6
    m = population('weight')
    assert np.allclose(m.weight,truth)
    observed = [np.load(PRIOR/f'libri/{i}.npz') for i in range(len(y))]
    pitch = np.array([a['pitch'][:,0] for a in observed]).ravel()
    size = np.array([a['dsp'][:,1] for a in observed]).ravel()
    z = {'pitch':pitch[:,None],'size':size[:,None],'pitch_size':np.c_[pitch,size],
         'source_shape':x['reduced'],'detail':x['detail']}
    estimates = {}
    a,b = np.array(list(combinations(range(130),2))).T
    # Compare only when neither person appeared in the fitted model.
    shared = np.zeros(len(a))
    order = {}
    for rep in range(10):
        with np.load(ROOT/f'fusion/{rep}.npz') as raw:
            group = raw['group']
            preds = {k:raw[k][0] for k in ['043','044','combined','flat','zero_pitch','multi']}
        for key in z:
            p = np.zeros_like(pitch)
            for k in range(5):
                tr = np.flatnonzero(group!=k)
                te = np.flatnonzero(group==k)
                mat = kernel(z[key],tr)
                w = weights(y[tr//2],long[tr//2])
                p[te] = ridge(mat,tr,te,truth[tr//2],w)[:,0]
            preds[key] = p
        together = group[::2][a]==group[::2][b]
        shared += together
        for key,p in preds.items():
            estimates.setdefault(key,np.zeros((130,2)))[:] += p.reshape(-1,2)/10.
            gap = p.reshape(-1,2)[a]-p.reshape(-1,2)[b]
            order.setdefault(key,np.zeros_like(gap))[together] += gap[together]
    scores = metrics(np.stack(list(estimates.values())),truth,'weight')
    scores.insert(0,'method',list(estimates))
    scores.to_csv(ROOT/'shortcuts.csv',index=False)
    print(scores[['method','o_correct','s_correct','o_rare','s_rare','o_mae','s_mae','o_light','s_light']].round(3))
    gap = truth[a]-truth[b]
    pdiff = 12*(pitch[::2][a]-pitch[::2][b])
    sdiff = size[::2][a]-size[::2][b]
    useful = (shared>0)&(abs(gap)>=1.-1.e-5)
    subsets = dict(all=useful,near_pitch=useful&(abs(pdiff)<=2),
                   matched=useful&(abs(pdiff)<=2)&(abs(sdiff)<.05),
                   pitch_opposes=useful&(gap*pdiff>0)&(abs(pdiff)>2),
                   size_opposes=useful&(gap*sdiff<0)&(abs(sdiff)>.05),
                   both_oppose=useful&(gap*sdiff<0)&(gap*pdiff>0)&(abs(pdiff)>2)&(abs(sdiff)>.05))
    rows = []
    for key,p in order.items():
        for mic in range(2):
            for name,use in subsets.items():
                hit = p[:,mic]*gap>0
                rows.append(dict(method=key,subset=name,mic=mic,n=use.sum(),right=hit[use].sum(),
                    people=np.unique(np.r_[a[use],b[use]]).size))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/'shortcuts-pairs.csv',index=False)
    print(result.query('mic==0').pivot(index='method',columns='subset',values='right').to_string())
    print({k:v.sum() for k,v in subsets.items()})
    d = pd.read_csv(OUT/'vi.tsv',sep='\t')
    votes = 8-np.stack([d[k].str.split('-',expand=True).astype(float).values for k in d.columns[1:]],axis=1)
    comparisons = []
    for i,name in enumerate(d.columns[1:]):
        p,q = votes[:,i],votes[:,6]
        cross = [spearmanr(p[:,j],np.delete(q,j,axis=1).mean(1)).statistic for j in range(4)]
        comparisons.append(dict(attribute=name,rho=spearmanr(p.mean(1),q.mean(1)).statistic,
                                individual_vs_other_three=np.mean(cross)))
    pd.DataFrame(comparisons).to_csv(ROOT/'attribute-relations.csv',index=False)


if __name__=='__main__':
    run()
