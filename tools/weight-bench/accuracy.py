"""Direct tests against listener-averaged thickness. Each song pair gets one vote."""
from itertools import combinations
from pathlib import Path
import numpy as np
import pandas as pd
from songs import corpus,labels
from acoustic import OUT
from vowel_data import rows
from vowels import linear_fit,PROJ
from compare_attempts import matched

HERE=Path(__file__).parent


def raw(level):
    if level=="clean":
        return rows("songs"),corpus().set_index("rec_id").legacy.to_dict()
    data,scores={},{}
    for i in range(1,7):
        with np.load(OUT/f"ratings_{level}_{i}.npz") as f:
            for k in f.files:
                if k.endswith("_app"):
                    scores[k[:-4]]=float(f[k])
                else:
                    data[k]=f[k].astype(float)
    return data,scores


def design():
    records=labels().merge(corpus()[["rec_id","app_hz"]],on="rec_id",validate="one_to_one")
    pairs=[]
    for person,g in records.groupby("singer"):
        for a,b in combinations(g.sort_values("song").itertuples(),2):
            # Preserve exact rating cutoffs after binary subtraction, e.g.
            # a printed 1.0 difference can be stored as 0.9999999999999996.
            pairs.append((person,a.song,b.song,a.rec_id,b.rec_id,round(a.thick-b.thick,9),round(b.thin-a.thin,9),
                          12*np.log2(a.app_hz/b.app_hz)))
    return pd.DataFrame(pairs,columns=["person","song1","song2","a","b","gap","thin","st"])


def predictions(d,level):
    data,scores=raw(level)
    w=linear_fit()[0]
    z={}
    for k,x in data.items():
        b=x[np.linspace(0,len(x)-1,180).astype(int),1:14]
        z[k]=np.column_stack([b@w,b@PROJ])
    d=d.copy()
    d["release"]=d.a.map(scores)-d.b.map(scores)
    d["matched"]=[matched(z[a],z[b]) for a,b in zip(d.a,d.b)]
    return d


def bootstrap(d,cols):
    aligned=d[cols].mul(np.sign(d.gap),axis=0)
    assert np.isfinite(aligned).all().all()
    hit=(aligned>0).astype(float)+.5*(aligned==0)
    good=hit.groupby(d.person).sum().to_numpy()
    n=d.groupby("person").size().to_numpy()
    idx=np.random.default_rng(42).integers(len(n),size=(10000,len(n)))
    draws=good[idx].sum(axis=1)/n[idx].sum(axis=1)[:,None]
    records=[]
    for j,k in enumerate(cols):
        lo,hi=np.percentile(draws[:,j],[2.5,97.5])
        diff=hit[k].mean()-hit[cols[0]].mean()
        dl,dh=np.percentile(draws[:,j]-draws[:,0],[2.5,97.5])
        records.append(dict(method=k,n=len(d),singers=len(n),correct=hit[k].sum(),
                wrong=len(d)-hit[k].sum(),pct=100*hit[k].mean(),low=100*lo,high=100*hi,
                vs_release_pp=100*diff,diff_low=100*dl,diff_high=100*dh))
    return records


def subsets(d):
    yield "all",d
    yield "gap >= 1",d[d.gap.abs()>=1]
    yield "within 1 st",d[d.st.abs()<=1]
    yield "over 1 st",d[d.st.abs()>1]
    yield "two labels agree",d[d.gap*d.thin>1.e-6]


def ratings(d,level,cols):
    records=[]
    for name in cols:
        correct=(d[name]*d.gap>0).astype(int)
        assert not (d[name]==0).any()
        # A performance is compared with all other non-tied songs from its singer.
        items=pd.concat([pd.DataFrame(dict(file=d[k],good=correct)) for k in ("a","b")])
        r=items.groupby("file").good.agg(["sum","count"])
        rate=100*r["sum"]/r["count"]
        freq=np.histogram(rate,[0,20,40,60,80,100])[0]
        assert freq.sum()==132
        records.append(dict(level=level,method=name,**dict(zip(["band0","band1","band2","band3","band4"],freq)),
                    mean_file=rate.mean(),median_file=rate.median(),zero=int((rate==0).sum()),
                    perfect=int((rate==100).sum()),mean_pair=100*correct.mean()))
    return records


def report(levels):
    d=design()
    d=d[d.gap.abs()>1.e-6].copy()
    assert len(d)==324
    for level in levels:
        p=predictions(d,level)
        cols=["release","matched"]
        rows=[dict(level=level,subset=key,**row) for key,g in subsets(p) for row in bootstrap(g,cols)]
        print(pd.DataFrame(rows).round(2).to_string(index=False),flush=True)
        agg=pd.DataFrame(ratings(p,level,cols))
        print(agg.round(2).to_string(index=False))
        pd.DataFrame(rows).to_csv(HERE/f"accuracy-{level}.csv",index=False,float_format="%.4f")
        agg.to_csv(HERE/f"accuracy-distribution-{level}.csv",index=False,float_format="%.4f")


if __name__=="__main__":
    report(["clean","medium"])
