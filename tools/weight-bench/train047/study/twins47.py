"""Independent matched-reader comparisons. No scoring function, learned weights or inferred labels."""
import numpy as np
import pandas as pd
from cohorts47 import read,S,group,dense,previous
from light_audio46 import read as earlier
from light_cases46 import frame_pairs,DIST


def features(i,j):
    v = previous(i,j)
    p = earlier(i,j)
    for k in ['raw','adjusted']:
        z = p[k]
        rel = z[:,2:].mean(1)
        v[k+'1'] = z[:,0]-rel
        v[k+'2'] = z[:,1]-rel
    good = v.use&np.isfinite(v[DIST]).all(1)
    return v[good].reset_index(drop=True)


def pairs(a,j):
    store = {r.number:features(r.number,j) for r in a.itertuples() if r.cohort!='rest'}
    rows = []
    cols = ['h12','corrected12','raw1','raw2','adjusted1','adjusted2','h1rel','hf_ratio','tilt','interharmonic']
    for left,right in [('missed','detected'),('missed','nearby'),('false_light','nearby'),('extreme','nearby'),
                       ('false_light','detected'),('detected','nearby'),('extreme','detected')]:
        for u in a[group(a,left)].itertuples():
            for v in a[group(a,right)].itertuples():
                x,y = store[u.number],store[v.number]
                p,q,d = frame_pairs(x,y)
                if len(p)<1:
                    continue
                gap = x.loc[p,cols].values-y.loc[q,cols].values
                np.testing.assert_allclose(gap[:,1],gap[:,4]-gap[:,5],atol=.00005)
                rows.append(dict(left=left,right=right,one=u.code,two=v.code,n=len(p),path=j,cost=np.median(d),
                      equal=u.votes==v.votes,mean=u.ref==v.ref,rating=u.ref,
                      near=(abs(x.f1.values[p]-2*x.f0.values[p])<100).mean(),
                      **dict(zip(cols,np.median(gap,axis=0))),
                      **dict(zip(['avg12','avg1','avg2'],gap[:,[1,4,5]].mean(0)))))
    return pd.DataFrame(rows)


def balance(df):
    cols = ['h12','corrected12','raw1','raw2','adjusted1','adjusted2','h1rel','hf_ratio','tilt','interharmonic']
    rows = []
    for (j,a,b),g in df.groupby(['path','left','right']):
        for selection,take in [('all',g),('same_mean',g[g['mean']]),('same_votes',g[g.equal]),
                       ('2334',g[g.equal&(g.rating==3)])]:
            for n in [1,3,5,10]:
                d = take[take.n>=n]
                if not len(d):
                    continue
                # Median of pair medians within each left reader. Include a linear decomposition
                # using nested means only. Neither treats repeated windows as independent speakers.
                med = d.groupby('one')[cols].median()
                dec = d.groupby('one')[['avg12','avg1','avg2']].mean().mean()
                rows.append(dict(path=j,left=a,right=b,selection=selection,threshold=n,u=len(med),v=d.two.nunique(),
                    pairs=len(d),frames=d.n.sum(),lower=(med.corrected12<0).sum(),**med.median().to_dict(),
                    **dec.to_dict()))
    out = pd.DataFrame(rows)
    out.to_csv(S/'balanced.csv',index=False)
    print(out.query("threshold==3 and left=='missed'")[['path','right','selection','u','v','pairs','lower',
              'corrected12','h1rel','avg12','avg1','avg2']].round(2).to_string(index=False))


def temporal(a):
    rows = []
    for r in a.itertuples():
        i,j = r.number,r.path
        v = previous(i,j)
        v = v[v.use]
        d = dense(i,j)
        d = d[d.standard]
        raw = d.corrected.to_numpy()
        if not len(raw):
            continue
        # Extreme dips often coincide with a subharmonic or rapid changes in the pitch estimate.
        # Report them, never silently delete or "repair" individual frames.
        low = raw< -7
        order = np.searchsorted(v.time,d.time)
        l = np.maximum(0,order-1)
        h = np.minimum(order,len(v)-1)
        ix = np.where(abs(v.time.values[l]-d.time.values)<abs(v.time.values[h]-d.time.values),l,h)
        st = abs(12*np.log2(v.f0.values[ix]/d.f0.values))
        overlap = abs(v.time.values[ix]-d.time.values)<.0201
        agree = overlap&(st<=.75)
        octave = overlap&(abs(st-12)<1.5)
        rows.append(dict(path=j,code=r.code,group=r.cohort,windows=len(raw),dips=low.sum(),common=overlap.sum(),
                  comparable=(overlap&low).sum(),consistent=(agree&low).sum(),octaves=(octave&low).sum(),
                  original=np.median(raw),common_median=np.median(raw[agree]) if any(agree) else np.nan,
                  dips_removed=np.median(raw[~low]) if any(~low) else np.nan))
    pd.DataFrame(rows).to_csv(S/'timing.csv',index=False)


if __name__=='__main__':
    d = read('readers')
    p = pd.concat([pairs(d[d.path==0],j) for j in [0,1]],ignore_index=True)
    p.to_csv(S/'twins.csv',index=False)
    balance(p)
    temporal(d)
