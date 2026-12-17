"""Audit one listener against three others, uncertainty in four votes, and confidence ranking."""
from itertools import product
import numpy as np
import pandas as pd
from scipy.stats import binomtest
from grid import ROOT,OUT,BANDS,population
from assess import weight_info


def stats(zone,z,label,k,subset,mic,truth):
    hit = (zone==label)[subset]
    count = int(hit.sum())
    ci = binomtest(count,len(hit)).proportion_ci(method='wilson')
    error = abs(z-truth)[subset]
    return dict(model=k,mic=mic,n=len(hit),correct=count,rate=hit.mean(),
                lo=ci.low,hi=ci.high,mae=error.mean(),p90=np.quantile(error,.90),
                big=(error>1).sum(),light=(label[subset]==0).sum(),
                light_found=((zone[subset]==0)&(label[subset]==0)).sum())


def main():
    truth = population('weight').weight.values
    raw = pd.read_csv(OUT/'vi.tsv',sep='\t')
    votes = 8.-raw['thick-thin'].str.split('-',expand=True).astype(float).values
    np.testing.assert_allclose(votes.mean(1),truth)
    zone = np.digitize(truth,BANDS)
    choices = np.digitize(votes,BANDS)
    majority = np.eye(3)[choices].sum(1).max(1)
    group = np.array(list(product(range(4),repeat=4)))
    resampled = np.digitize(votes[:,group].mean(-1),BANDS)
    stable = (resampled==zone[:,None]).mean(1)
    views = dict(all=majority>=2,split=majority==2,three=majority==3,unanimous=majority==4,
                 stable_90=stable>=.90,unstable=stable<.70)
    long,rare = weight_info()
    views.update(long=long,rare=rare)
    scores = np.load(ROOT/'weight-nested.npz')
    gate = np.load(ROOT/'router.npz')
    signal = np.load(ROOT/'fusion-confidence.npz')
    methods = {'044':scores['044'],'046_residual':scores['residual'],'046_top25':scores['top25'],
               'assisted_gate':gate['probability_gate']}
    summary,ranks,judges = [],[],[]
    for mic in range(2):
        for name,values in methods.items():
            z = values[:,mic]
            pred = np.digitize(z,BANDS)
            for label,subset in views.items():
                if subset.any():
                    row = stats(pred,z,zone,name,subset,mic,truth)
                    summary.append(dict(group=label,vote_hits=(pred[subset,None]==choices[subset]).mean(),
                                        resampled_agreement=stable[subset].mean(),**row))
        z = scores['044'][:,mic]
        pred = np.digitize(z,BANDS)
        for key,u in [('gate',gate['gate'][:,mic]),('direct',gate['confidence'][:,mic]),
                      ('gaussian',signal['gaussian'][mic::2]),('agreement',signal['agreement'][mic::2])]:
            for j,ids in enumerate(np.array_split(np.argsort(-u),5)):
                ranks.append(dict(rank=j+1,source=key,mean=u[ids].mean(),
                                  **stats(pred,z,zone,'044',ids,mic,truth)))
        for j in range(4):
            other = np.delete(votes,j,axis=1).mean(1)
            label = np.digitize(other,BANDS)
            for name,p in [('one_vote',votes[:,j]),('044',z)]:
                judges.append(dict(vote=j,**stats(np.digitize(p,BANDS),p,label,name,
                                                  np.arange(len(truth)),mic,other)))
    a,b,c = map(pd.DataFrame,[summary,ranks,judges])
    a.to_csv(ROOT/'agreement.csv',index=False)
    b.to_csv(ROOT/'confidence-groups.csv',index=False)
    c.to_csv(ROOT/'vote-check.csv',index=False)
    print(a.query("model=='044'").round(3).to_string(index=False))
    print(b.query("source=='gate'").round(3).to_string(index=False))
    print(c.groupby(['model','mic'])[['correct','mae','p90']].mean().round(3))


if __name__=='__main__':
    main()
