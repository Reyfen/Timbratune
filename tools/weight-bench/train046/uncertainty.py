"""Descriptive paired intervals. The unit of resampling is a speaker or singer."""
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.metrics import roc_auc_score
from grid import ROOT,OUT,BANDS,population
from accuracy import design


def grouped_improvement(group,use,hit,reference,seed=46477):
    people = np.unique(group[use])
    diff = hit.astype(float)-reference.astype(float)
    numerator = np.array([diff[use&(group==s)].sum() for s in people])
    denominator = np.array([(use&(group==s)).sum() for s in people])
    draw = np.random.default_rng(seed).integers(len(people),size=(10000,len(people)))
    b = numerator[draw].sum(1)/denominator[draw].sum(1)
    lo,hi = np.quantile(b,[.025,.975])
    return dict(n=int(use.sum()),people=len(people),correct=hit[use].sum(),reference=reference[use].sum(),
                improved=(use&hit&~reference).sum(),worse=(use&~hit&reference).sum(),
                advantage=diff[use].mean(),lo=lo,hi=hi)


def songs():
    d = design()
    y = d.gap.to_numpy()
    who = d.person.to_numpy()
    p = np.load(ROOT/'song-transfer.npz')
    q = np.load(ROOT/'relative.npz')
    np.testing.assert_array_equal(p['043'],q['043'])
    results,coverage = [],[]
    choices = dict(assisted=p['043'],release=q['032'],flatten=q['flatten_blend'],
                   transfer=p['acoustic_all_blend'],opposed=p['contrast_either_blend'])
    for mic in range(2):
        prior = p['043'][:,mic]
        for name,value in choices.items():
            z = value[:,mic]
            for label,use in [('all',abs(y)>1.e-6),('large',abs(y)>=1),
                              ('opposed',(abs(y)>=1)&(y*d.st.values>0))]:
                stats = grouped_improvement(who,use,z*y>0,prior*y>0)
                results.append(dict(method=name,mic=mic,measure=label,**stats))
            for n in [32,65,81,162,243,324]:
                ids = np.argsort(-np.where(abs(y)>1.e-6,abs(z),-1))[:n]
                correct = z[ids]*y[ids]>0
                large = abs(y[ids])>=1
                coverage.append(dict(method=name,mic=mic,n=n,correct=correct.sum(),large=large.sum(),
                                     large_wrong=(large&~correct).sum()))
    result = pd.DataFrame(results)
    result.to_csv(ROOT/'relative-intervals.csv',index=False)
    pd.DataFrame(coverage).to_csv(ROOT/'relative-coverage.csv',index=False)
    print(result.query("method=='transfer'").round(3).to_string(index=False))


def speech():
    data = np.load(ROOT/'router.npz')
    true = population('weight').weight.to_numpy()
    raw = 1+6*np.load(OUT/'weight044/repeated.npz')['blend_reduced'].reshape(-1,2)
    rows = []
    for mic in range(2):
        reference = np.digitize(raw[:,mic],BANDS)==np.digitize(true,BANDS)
        for key in ['044','probability_gate','contrast_either','flat_mix','stack']:
            z = data[key][:,mic]
            hit = np.digitize(z,BANDS)==np.digitize(true,BANDS)
            stats = grouped_improvement(np.arange(130),np.ones(130,bool),hit,reference)
            rows.append(dict(method=key,mic=mic,**stats))
    pd.DataFrame(rows).to_csv(ROOT/'speech-intervals.csv',index=False)


def gate_audit():
    from router import routing
    meta = population('weight')
    actual = meta.weight.to_numpy()
    raw = 1+6*np.load(OUT/'weight044/repeated.npz')['blend_reduced'].reshape(-1,2)
    cache = np.load(ROOT/'router.npz')
    from grid import PRIOR
    ref = []
    for i in range(len(meta)):
        with np.load(PRIOR/f'libri/{i}.npz') as q:
            ref.append(np.stack([q['pitch'][:,0],q['dsp'][:,1]]))
    p,s = np.array(ref).transpose(1,0,2).reshape(2,-1)
    estimates,details = [],[]
    for r in range(10):
        with np.load(ROOT/f'fusion/{r}.npz') as z:
            prev,g = z['044'],z['group']
        with np.load(ROOT/f'gates/{r}.npz') as z:
            inputs = {k:z[k] for k in z.files}
        inputs['044'] = prev
        methods,conf = routing(inputs,g,actual.repeat(2),p,s)
        estimates.append(conf['gate'].reshape(-1,2))
        for mic in range(2):
            correct = np.digitize(prev[0,mic::2],BANDS)==np.digitize(actual,BANDS)
            for k in range(5):
                idx = g[::2]==k
                if len(np.unique(correct[idx]))<2:
                    continue
                auc = roc_auc_score(correct[idx],estimates[-1][idx,mic])
                details.append(dict(partition=r,mic=mic,fold=k,auc=auc))
    np.testing.assert_allclose(np.mean(estimates,0),cache['gate'])
    pd.DataFrame(details).to_csv(ROOT/'gate-folds.csv',index=False)
    table = []
    rng = np.random.default_rng(46500)
    idx = rng.integers(len(actual),size=(5000,len(actual)))
    for mic in range(2):
        for name,z in [('044',raw),('044_cpu',cache['044'])]:
            hit = np.digitize(z[:,mic],BANDS)==np.digitize(actual,BANDS)
            for key,score in [('gate',cache['gate'][:,mic]),('direct',cache['confidence'][:,mic]),
                              ('first_half',np.mean(estimates[:5],0)[:,mic]),
                              ('second_half',np.mean(estimates[5:],0)[:,mic])]:
                ranks = rankdata(score[idx],axis=1)
                ok = hit[idx].astype(float)
                n = ok.sum(1)
                auc = ((ok*ranks).sum(1)-n*(n+1)*.5)/(n*(len(hit)-n))
                lo,hi = np.quantile(auc,[.025,.975])
                good = np.argsort(-score)[:65]
                table.append(dict(mic=mic,base=name,signal=key,auc=roc_auc_score(hit,score),lo=lo,hi=hi,
                                  correct_top65=hit[good].sum()))
    tab = pd.DataFrame(table)
    tab.to_csv(ROOT/'gate-audit.csv',index=False)
    print(tab.round(3).to_string(index=False))
    print(pd.DataFrame(details).groupby('mic').auc.mean())


if __name__=='__main__':
    songs()
    speech()
    gate_audit()
