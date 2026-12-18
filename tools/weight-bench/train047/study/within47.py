"""Natural pitch movement inside one reading with local resonance and level controls."""
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from cohorts47 import read,S,group,GROUPS,previous


def compare(x,limit):
    # Split into disjoint 250 ms blocks of alternating parity. This allows close time
    # comparisons without ever using a window twice within one condition.
    odd = np.floor(x.time*4).astype(int)%2==1
    a,b = x[odd],x[~odd]
    if not len(a) or not len(b):
        return
    coords = lambda g:g[['f1','f2','f3','level']].values/[120,250,350,4]
    f = 12*np.log2(a.f0.values[:,None]/b.f0.values)
    time = abs(a.time.values[:,None]-b.time.values)
    block = (time<.25)|(cdist(coords(a),coords(b),'chebyshev')>1)
    if limit=='near':
        block |= abs(f)>.5
    else:
        block |= (abs(f)<2)|(abs(f)>5)
    score = cdist(coords(a),coords(b))
    i,j = linear_sum_assignment(np.where(block,1.e5,score))
    ok = ~block[i,j]
    i,j = i[ok],j[ok]
    if len(i)<3:
        return
    delta = f[i,j]
    result = dict(n=len(i),pitch=np.median(abs(delta)),cost=np.median(score[i,j]))
    for key in ['h12','corrected12','h1rel','hf_ratio','tilt','level']:
        gap = (a[key].values[i]-b[key].values[j])*np.sign(delta)
        result[key] = np.median(gap)
        result[key+'_abs'] = np.median(abs(gap))
    return result


def main():
    d = read('readers')
    rows = []
    summaries = []
    rng = np.random.default_rng(744722)
    for r in d.itertuples():
        v = previous(r.number,r.path)
        x = v[v.use].dropna(subset=['f1','f2','f3'])
        for label in ['near','move']:
            c = compare(x,label)
            if c is not None:
                rows.append(dict(code=r.code,path=r.path,condition=label,**c))
    df = pd.DataFrame(rows)
    df.to_csv(S/'within-reader.csv',index=False)
    for j,g in df.groupby('path'):
        for tag in GROUPS+['all','all_light','all_nearby','all_heavy']:
            a = d[d.path==j]
            choices = a.code[group(a,tag)]
            both = g[g.code.isin(choices)].groupby('code').size()
            for condition in ['near','move']:
                x = g[(g.condition==condition)&g.code.isin(both[both==2].index)]
                if not len(x):
                    continue
                draws = rng.integers(0,len(x),size=(4000,len(x)))
                for key in ['h12','corrected12','h1rel','hf_ratio','tilt','level']:
                    lo,hi = np.quantile(np.median(x[key].values[draws],axis=1),[.025,.975])
                    summaries.append(dict(group=tag,path=j,condition=condition,cue=key,people=len(x),k=x.n.sum(),
                        pitch=x.pitch.median(),cost=x.cost.median(),median=x[key].median(),positive=(x[key]>0).sum(),
                        low=lo,high=hi,magnitude=x[key+'_abs'].median()))
    q = pd.DataFrame(summaries)
    q.to_csv(S/'within.csv',index=False)
    print(q.query("path==0 and group in ['all','all_light'] and cue in ['h12','corrected12']").round(3).to_string(index=False))


if __name__=='__main__':
    main()
