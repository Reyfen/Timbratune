"""Compare single excerpts and pooled attempts against the whole-performance ratings."""
import numpy as np
import pandas as pd
from accuracy import bootstrap, design, HERE
from acoustic import OUT
from hybrid_eval import calibration, folds, predict, residual_model
from compare_attempts import matched
from vowels import linear_fit, PROJ


def clips(level):
    linear=linear_fit()[0]
    w=residual_model()
    records={}
    for i in range(1,7):
        with np.load(OUT/f"short_paired_{i}.npz") as noisy, np.load(OUT/f"confidence_song_{i}.npz") as clean:
            pool=clean if level=="clean" else noisy
            for key in pool.files:
                if not key.endswith("_legacy"):
                    continue
                k=key[:-7]
                x=pool[k]
                if len(x)<8:
                    continue
                if level=="clean":
                    v=x
                    pitch=x[:,-2]
                else:
                    b=x[:,1:14]
                    v=np.column_stack([b@linear,b@PROJ])
                    pitch=x[:,-1]
                records[k]=(float(pool[key]),v,12*np.median(pitch),noisy[k+"_"+level]@w)
    return records


def collect(d,c,level):
    data=clips(level)
    out=[]
    for r in d.itertuples():
        scale=c.loc[r.Index]
        for j in range(8):
            a,b=data.get(f"{r.a}_{j}"),data.get(f"{r.b}_{j}")
            if a is None or b is None:
                continue
            raw=a[0]-b[0]
            m=matched(a[1],b[1])
            candidate=predict(raw,m,a[2]-b[2],a[3]-b[3],scale.adaptive,scale.residual)
            out.append((r.Index,r.person,r.gap,raw,scale.legacy*raw,float(candidate)))
    df=pd.DataFrame(out,columns=["pair","person","gap","release","scaled","hybrid"]).dropna()
    return df


def report(level,df):
    rows=[]
    for how,d in [("single",df),("median",df.groupby("pair").median(numeric_only=True).reset_index())]:
        assert d.person.nunique()==22
        for scope,sub in [("all",d),("gap >= 1",d[d.gap.abs()>=1])]:
            ranked=sub[sub.gap.abs()>1.e-6]
            for row in bootstrap(ranked,["release","hybrid"]):
                name="scaled" if row["method"]=="release" else "hybrid"
                e=abs(sub[name]-sub.gap)
                rows.append(dict(level=level,how=how,scope=scope,**row,
                                 total=len(sub),mae=e.mean(),p90=e.quantile(.9),zero_mae=sub.gap.abs().mean()))
    return rows


if __name__=="__main__":
    d=design()
    c=calibration(d,list(folds(d)))
    rows=[]
    for level in ["clean","medium"]:
        df=collect(d,c,level)
        print(level,"shared sections per pair",df.groupby("pair").size().value_counts().sort_index().to_dict())
        rows.extend(report(level,df))
    result=pd.DataFrame(rows)
    print(result.round(3).to_string(index=False))
    result.to_csv(HERE/"short-test.csv",index=False,float_format="%.6f")
