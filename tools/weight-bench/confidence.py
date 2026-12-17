"""Descriptive direction repeatability. A repeat is a new passage section and/or microphone."""
from pathlib import Path
import numpy as np
import pandas as pd
from acoustic import OUT
from confidence_noise import LEVELS

HERE = Path(__file__).parent
KEYS = ["a","b","mic","section"]
METHODS = ["release","matched"]
CASES = ["fixed","other","mild","medium","strong","mic_only"]
GROUPS = ["0-<20","20-<40","40-<60","60-<80","80-100"]


def load():
    d = pd.read_csv(OUT/"confidence_pairs.csv")
    assert len(d)==480 and not d.duplicated(KEYS).any() and d.previous_vote.abs().sum()==61
    assert (d[METHODS].abs()>0).all().all()
    for level in LEVELS:
        if level=="clean":
            continue
        alt = pd.read_csv(OUT/f"degraded_{level}.csv")
        assert d[KEYS].equals(alt[KEYS])
        d[[f"{name}_{level}" for name in METHODS]] = alt[METHODS]
    return d


def targets(d, case):
    # Both estimates in each comparison must use the same device. Never
    # compare a take on one channel to another take on another channel.
    def equal(key):
        x=d[key].to_numpy()
        return x[:,None]==x[None,:]
    sel=equal("a") & equal("b")
    sel &= equal("mic") if case not in ("other","mic_only") else ~equal("mic")
    sel &= equal("section") if case=="mic_only" else ~equal("section")
    n={"other":21,"mic_only":3}.get(case,7)
    assert (sel.sum(axis=1)==n).all() and not sel.diagonal().any()
    return np.nonzero(sel)[1].reshape(len(d),n)


def stats(hit,err,mask):
    h=hit[mask]
    e=err[mask]
    valid=np.isfinite(h)
    n=valid.sum(axis=1)
    confidence=100*np.nansum(h,axis=1)/n
    summary=dict(count=len(h),usable_repeats=int(valid.sum()),
                 average=confidence.mean(),median=np.median(confidence),
                 lowest=confidence.min(),highest=confidence.max(),
                 reversal_rate=100-confidence.mean(),
                 abs_delta_p50=np.nanmedian(e),abs_delta_p95=np.nanpercentile(e,95),
                 unanimous=int(np.sum(confidence==100)))
    return summary


def study(d):
    summary,groups,by_file,series = [],[],[],[]
    table=d[KEYS+["previous_vote"]].copy()
    table["start_s"]=4*d.section
    table["previous_vote"]=table.previous_vote.astype(int)
    for name in METHODS:
        x=d[name].to_numpy()
        table[name+"_difference_db"]=x
        for case in CASES:
            target=targets(d,case)
            alt=name+"_"+case if case in LEVELS else name
            y=d[alt].to_numpy()[target]
            h=np.where(np.isfinite(y),(y*x[:,None]>0).astype(float),np.nan)
            e=abs(y-x[:,None])
            counts=np.isfinite(h).sum(axis=1)
            assert counts.min()>0
            agree=np.nansum(h,axis=1).astype(int)
            pct=100*agree/counts
            group=np.minimum((5*agree)//counts,4)
            fields=dict(method=name,condition=case)
            prefix=f"{name}_{case}"
            table[prefix+"_agree"]=agree
            table[prefix+"_tested"]=counts
            table[prefix+"_pct"]=pct
            table[prefix+"_p95_db"]=np.nanpercentile(e,95,axis=1)
            # Scores of 100 or 0 can occur with limited comparisons.
            for subset,mask in [("all",np.ones(len(d),bool)),("alert",d.previous_vote!=0),
                                ("no_alert",d.previous_vote==0),("usb",d.mic=="usb")]:
                summary.append(dict(**fields,subset=subset,**stats(h,e,mask)))
            for j,label in enumerate(GROUPS):
                mask=group==j
                r=stats(h,e,mask) if mask.any() else dict(count=0)
                groups.append(dict(**fields,band=label,percent=100*mask.mean(),**r))
            for s in range(8):
                mask=d.section==s
                series.append(dict(**fields,start_s=4*s,**stats(h,e,mask)))
            for key in sorted(set(d.a)|set(d.b)):
                for mic in d.mic.unique():
                    mask=((d.a==key)|(d.b==key))&(d.mic==mic)
                    assert mask.sum()==40
                    by_file.append(dict(**fields,recording=key,mic=mic,**stats(h,e,mask)))
            if case in LEVELS:
                same=d[alt].to_numpy()
                keep=np.isfinite(same)
                dif=abs(same[keep]-x[keep])
                print("Same words with added noise",name,case,"usable",keep.sum(),
                      "agree",round(100*np.mean((same*x)[keep]>0),1),
                      "median / 95% change",np.percentile(dif,[50,95]).round(2))
    tables=dict(pairs=table,summary=pd.DataFrame(summary),groups=pd.DataFrame(groups),
                files=pd.DataFrame(by_file),time=pd.DataFrame(series))
    for k,data in tables.items():
        data.to_csv(HERE/("confidence-"+k+".csv"),index=False,float_format="%.5f")
    return tables


def pitch_split(table):
    # One common pitch gap per take pair, across all devices and sections.
    pitch={}
    for take in set(table.a)|set(table.b):
        files=list((OUT/"confidence032").glob(take+"_*.csv"))
        files=[f for f in files if f.stem.rsplit("_",2)[0]==take]
        assert len(files)==32
        pitch[take]=np.median([pd.read_csv(x).f0.median() for x in files])
    gap=12*abs(np.log2(table.a.map(pitch)/table.b.map(pitch)))
    result=[]
    for label,mask in [("up to 3",gap<=3),("over 3 to 9",(gap>3)&(gap<=9)),("over 9",gap>9)]:
        df=table[mask]
        row=dict(semitones=label,pairs=df.groupby(["a","b"]).ngroups,comparisons=len(df))
        for name in METHODS:
            for case in ["fixed","other"]:
                k=name+"_"+case
                row[k]=df[k+"_pct"].mean()
        result.append(row)
    data=pd.DataFrame(result)
    data.to_csv(HERE/"confidence-pitch.csv",index=False,float_format="%.4f")
    return data


def controls():
    out=[]
    for level in LEVELS:
        d=pd.read_csv(OUT/f"control_{level}.csv")
        assert len(d)==185 and d.person.nunique()==37
        for name in METHODS:
            # Positive upper shelf lowers release H1-A3. This orientation
            # tests the known filter only, independently of app weight labels.
            k=-1 if name=="release" else 1
            base=d.loc[d.tilt==0,name].abs()
            for same in [False,True]:
                z=d[(d.same==same)&(d.tilt!=0)].copy()
                assert len(z)==74
                z["aligned"]=k*np.sign(z.tilt)*z[name]
                z["good"]=(z.aligned>0).astype(float).where(z.aligned.notna())
                by=z.groupby("person").good.agg(["sum","count"])
                rng=np.random.default_rng(8149)
                idx=rng.integers(len(by),size=(10000,len(by)))
                samples=by["sum"].to_numpy()[idx].sum(axis=1)/by["count"].to_numpy()[idx].sum(axis=1)
                lo,hi=np.percentile(samples,[2.5,97.5])
                out.append(dict(level=level,method=name,same_words=same,available=z.good.count(),
                         correct=int(z.good.sum()),right_pct=100*z.good.mean(),low=100*lo,high=100*hi,
                         wrong_pct=100*(1-z.good.mean()),response_db=z.aligned.median(),
                         unfiltered_n=base.count(),unfiltered_p95_db=base.quantile(.95)))
    q=pd.DataFrame(out)
    q.to_csv(HERE/"confidence-controls.csv",index=False,float_format="%.5f")
    return q


if __name__=="__main__":
    result=study(load())
    print(result["summary"].query("subset=='all'").round(2).to_string(index=False))
    print(result["groups"].query("condition in ['fixed','other']").round(2).to_string(index=False))
    print(controls().round(2).to_string(index=False))
    print(pitch_split(result["pairs"]).round(2).to_string(index=False))
