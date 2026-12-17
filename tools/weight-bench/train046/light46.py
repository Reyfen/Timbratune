"""Identify whether light voices disappear in the ensemble or already at the individual estimators."""
import numpy as np
import pandas as pd
from grid import ROOT,BANDS,folds,population
from assess import weight_info
from consensus46 import votes,groups


def networks():
    choice = pd.read_csv(ROOT/'weight-crossnet-choices.csv')
    g = folds('weight')
    for matched in [True,False]:
        for group in ['pooled','residual']:
            rows = choice[(choice.group==group)&(choice.matched==matched)]
            estimates = np.empty((25,130,2))
            for k in range(5):
                block = rows[rows.fold==k]
                assert len(block)==25 and block.cost.is_monotonic_increasing
                for i,r in enumerate(block.itertuples()):
                    with np.load(ROOT/f'crossnet/weight/{r.train}.npz') as raw:
                        estimates[i,g==k] = raw[r.method][r.test,g==k]
            label = group+('_matched' if matched else '_crossed')
            with np.load(ROOT/'weight-crossnet.npz') as raw:
                np.testing.assert_allclose(estimates.mean(0),raw[label+'_25'],atol=.00001)
            yield label,estimates
    estimates = []
    for r in range(10):
        with np.load(ROOT/f'fusion/{r}.npz') as raw:
            estimates += [raw[k][0].reshape(-1,2) for k in ['043','harmonics']]
    with np.load(ROOT/'channel-scores.npz') as raw:
        np.testing.assert_allclose(np.mean(estimates,0),raw['prior'][:,:2],atol=.00005)
    yield 'refit_members',np.stack(estimates)


def run():
    y = population('weight').weight.to_numpy()
    truth,_,masks = groups(votes())
    long,rare = weight_info()
    stats = []
    for name,p in networks():
        for j in range(2):
            v = p[:,:,j]
            count = (v<BANDS[0]).sum(0)
            mean = np.digitize(v.mean(0),BANDS)
            def record(method,pred):
                hit = pred==truth
                stats.append(dict(source=name,mic=j,method=method,members=len(v),correct=hit.sum(),
                    light=hit[truth==0].sum(),false_light=((pred==0)&(truth!=0)).sum(),
                    heavy=hit[truth==2].sum(),reversed=(abs(pred-truth)==2).sum(),long=hit[long].sum(),
                    rare=hit[rare].sum(),stable_light=hit[masks['light_stable']].sum(),
                    member_recall=(v[:,truth==0]<BANDS[0]).mean()))
            record('mean',mean)
            record('median',np.digitize(np.median(v,0),BANDS))
            record('vote',np.eye(3)[np.digitize(v,BANDS)].sum(0).argmax(1))
            for n in [1,2,5,10]:
                record(f'light_{n}',np.where(count>=n,0,mean))
            for factor in [1.15,1.3,1.5]:
                record(f'expand_{factor}',np.digitize(4+factor*(v.mean(0)-4),BANDS))
    df = pd.DataFrame(stats)
    df.to_csv(ROOT/'light.csv',index=False)
    print(df.query("method in ['mean','light_1','light_5','expand_1.3']").round(3).to_string(index=False))


if __name__=='__main__':
    run()
