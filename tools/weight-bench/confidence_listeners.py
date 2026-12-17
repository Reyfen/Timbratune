"""Does consistency across passages predict the ordering of whole-performance ratings?"""
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import numpy as np
import pandas as pd
from acoustic import OUT, resample
from confidence import GROUPS, HERE
from compare_attempts import matched, frames
from songs import clips, labels
from vowels import linear_fit
from guard import train_guard
from vowel_data import rows

LENGTH=44100*4


def excerpts(song,w,reg):
    dest=OUT/f"confidence_song_{song}.npz"
    if not dest.exists():
        runner=OUT/"032/probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll"
        cache={}
        with TemporaryDirectory(dir=OUT) as tmp:
            for info,x in clips(song):
                assert len(x)>=8*LENGTH, (info["rec_id"],len(x))
                for i,start in enumerate(np.linspace(0,len(x)-LENGTH,8).astype(int)):
                    key=f"{info['rec_id']}_{i}"
                    y=x[start:start+LENGTH]
                    y.astype("<f8").tofile(Path(tmp)/(key+".pcm"))
                    z=resample(y,44100)
                    cache[key]=np.vstack([frames(part,w,reg) for part in np.split(z,2)])
            subprocess.run(["dotnet",runner,tmp,tmp],cwd=runner.parent,check=True)
            for key in list(cache):
                cache[key+"_legacy"]=pd.read_csv(Path(tmp)/(key+".csv")).legacy.mean()
            np.savez(dest,**cache)
        print("Analyzed song",song,flush=True)
    with np.load(dest) as f:
        return {k:f[k] for k in f.files}


def collect():
    w=linear_fit()[0]
    reg=train_guard(rows("jumps"),w)
    pool={k:v for song in range(1,7) for k,v in excerpts(song,w,reg).items()}
    cases=[]
    for person,q in labels().groupby("singer"):
        for a,b in combinations(q.itertuples(),2):
            gap=a.thick-b.thick
            if abs(gap)<1.e-6:
                continue
            for i in range(8):
                x,y=f"{a.rec_id}_{i}",f"{b.rec_id}_{i}"
                cases.append((person,a.song,b.song,i,gap,pool[x+"_legacy"]-pool[y+"_legacy"],
                              matched(pool[x],pool[y])))
    return pd.DataFrame(cases,columns=["person","a","b","section","gap","release","matched"])


def test(d,minimum=8):
    assert len(d)==324*8
    print("Paired sections",len(d),"missing by algorithm",d[["release","matched"]].isna().sum().to_list())
    # Identical support for both methods. Check sensitivity to missing sections.
    keys=["person","a","b"]
    d=d.dropna().copy()
    d["n"]=d.groupby(keys).section.transform("size")
    d=d[d.n>=minimum].copy()
    print("At least",minimum,"sections. Song pairs",d.groupby(keys).ngroups,"singers",d.person.nunique())
    people=np.sort(d.person.unique())
    rng=np.random.default_rng(117)
    idx=rng.integers(len(people),size=(10000,len(people)))
    results=[]
    for field in ["release","matched"]:
        assert (d[field]!=0).all()
        d["up"]=d[field]>0
        d["same"]=d.groupby(keys+["up"]).section.transform("size")-1
        d["good"]=(d[field]*d.gap)>0
        d["band"]=np.minimum((d.same*5)//(d.n-1),4)
        selections=[("all",d)]+[(tag,d[d.band==i]) for i,tag in enumerate(GROUPS)]
        selections+=[("100",d[d.same==d.n-1]),("pair majority",d[(d.same+1)>d.n/2].drop_duplicates(keys))]
        for label,sub in selections:
            if len(sub)==0:
                continue
            cluster=sub.groupby("person").good.agg(["sum","count"]).reindex(people,fill_value=0)
            n=cluster["count"].to_numpy()[idx].sum(axis=1)
            totals=cluster["sum"].to_numpy()[idx].sum(axis=1)
            lo,hi=np.percentile(100*totals[n>0]/n[n>0],[2.5,97.5])
            results.append(dict(method=field,band=label,sections=len(sub),pairs=sub.groupby(keys).ngroups,
                     singers=sub.person.nunique(),agree=int(sub.good.sum()),pct=100*sub.good.mean(),
                     lower=lo,upper=hi))
    report=pd.DataFrame(results)
    file="confidence-listeners.csv" if minimum==8 else "confidence-sensitivity.csv"
    report.to_csv(HERE/file,index=False,float_format="%.4f")
    print(report.round(1).to_string(index=False))


if __name__=="__main__":
    data=collect()
    test(data)
    test(data,5)
