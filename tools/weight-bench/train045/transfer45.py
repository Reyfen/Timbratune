"""External tests using only the aggregated listener impressions and reported acoustics."""
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from prepare45 import ROOT,DATA,inventory,worker
from challenge45 import predict


def main():
    ratings = pd.read_csv(DATA/'labels/ratings.csv')
    # Difference between two response percentages. Leave other responses in
    # the denominator, and average equally over the published listener groups.
    use = ratings.scale.isin(['gender_category:man','gender_category:woman'])
    tab = ratings[use].pivot(index=['rec_id','rater_group'],columns='scale',values='value')
    assert len(tab)==720 and tab.notna().all().all()
    g = (tab['gender_category:man']-tab['gender_category:woman']).groupby('rec_id').mean()
    meta = inventory().set_index('rec_id').loc[g.index]
    assert len(meta)==240 and meta.speaker_uid.nunique()==20
    tasks = [('transfer',i,key,str(DATA/path)) for i,(key,path) in enumerate(meta.audio_path.items())]
    with ProcessPoolExecutor(5) as pool:
        list(pool.map(worker,tasks))
    inputs = []
    for _,i,key,path in tasks:
        with np.load(ROOT/'transfer'/f'{i}.npz') as raw:
            assert raw['rec'].item()==key
            inputs.append({k:raw[k] for k in raw.files if k!='rec'})
    x = {k:np.vstack([v[k] for v in inputs]) for k in inputs[0]}
    scores = predict(x)
    scores['F0'] = np.c_[x['dsp'][:,:2],-x['pitch'][:,0]]
    scores['fixed_plus'] = np.c_[x['dsp'][:,:2],x['dsp'][:,2]+x['dsp'][:,0]/40.]
    reported = pd.read_csv(DATA/'labels/acoustics_reported.csv')
    ref = reported[reported.measure=='sentVTL'].set_index('rec_id').loc[g.index,'value'].values
    assert np.isfinite(ref).all()
    people = meta.speaker_uid.to_numpy()
    text = meta.text_id.to_numpy()
    pairs = [(a,b) for a,b in combinations(range(len(g)),2) if people[a]==people[b]]
    a,b = np.array(pairs).T
    gap = g.values[a]-g.values[b]
    records,changes,intervals = [],[],[]
    rng = np.random.default_rng(45117)
    for mic in range(2):
        baseline = scores['fixed'][mic::2,2]
        for kind,mask in [('all',abs(gap)>1.e-6),('large',abs(gap)>=20.)]:
            who = people[a[mask]]
            ids = np.unique(who)
            sample = rng.integers(len(ids),size=(10000,len(ids)))
            count = np.array([(who==i).sum() for i in ids])
            reference_hits = ((baseline[a]-baseline[b])*gap>0)[mask].astype(float)
            for name in ['solo','focus','shared','wide','F0','fixed_plus']:
                v = scores[name][mic::2,2]
                delta = ((v[a]-v[b])*gap>0)[mask].astype(float)-reference_hits
                totals = np.array([delta[who==i].sum() for i in ids])
                draws = 100*totals[sample].sum(1)/count[sample].sum(1)
                lo,hi = np.percentile(draws,[2.5,97.5])
                intervals.append(dict(method=name,mic=mic,group=kind,gain_pp=100*delta.mean(),low=lo,high=hi))
    pd.DataFrame(intervals).to_csv(ROOT/'transfer-intervals.csv',index=False)
    print('Duration seconds',meta.duration_s.min(),meta.duration_s.median(),meta.duration_s.max())
    for method,arr in scores.items():
        for mic in range(2):
            v = arr[mic::2,2]
            s = arr[mic::2,1]
            def within(y,z):
                return np.median([spearmanr(y[people==who],z[people==who]).statistic for who in np.unique(people)])
            records.append(dict(method=method,mic=mic,rho=spearmanr(v,g.values).statistic,
                                within=within(v,g.values),size_rho=spearmanr(s,ref).statistic,
                                size_within=within(s,ref)))
            correct = (v[a]-v[b])*gap>0
            for key,mask in [('all',abs(gap)>1.e-6),('large',abs(gap)>=20.),
                             ('same_text',(text[a]==text[b])&(abs(gap)>1.e-6)),
                             ('same_large',(text[a]==text[b])&(abs(gap)>=20.))]:
                changes.append(dict(method=method,mic=mic,group=key,n=mask.sum(),
                                    speakers=len(np.unique(people[a[mask]])),correct=correct[mask].sum()))
    result = pd.DataFrame(records)
    result.to_csv(ROOT/'transfer.csv',index=False)
    print(result.round(3).to_string(index=False))
    comp = pd.DataFrame(changes)
    comp.to_csv(ROOT/'transfer-pairs.csv',index=False)
    print(comp[comp.mic==0].pivot(index='method',columns='group',values='correct').to_string())
    print(comp.groupby('group')[['n','speakers']].first().to_string())


if __name__=='__main__':
    main()
