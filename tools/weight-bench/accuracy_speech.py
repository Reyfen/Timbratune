"""Cross-speaker stress test on thick–thin ratings. Each test pair uses one common unseen fit."""
from pathlib import Path
import numpy as np
import pandas as pd
import soundfile as sf
from acoustic import OUT, FS, resample
from compare_attempts import matched
from vowels import linear_fit, PROJ
from voice_frames import analyze
from accuracy import HERE


def source():
    tab=pd.read_csv(OUT/"vi.tsv",sep="\t")
    tab["rec_id"]=tab.wav_path.map(lambda k:Path(k).stem)
    d=tab.merge(pd.read_csv(OUT/"manual_extra.csv"),on="rec_id",validate="one_to_one")
    assert len(d)==130 and d.rec_id.str.split("_").str[0].nunique()==130
    votes=8-d["thick-thin"].str.split("-",expand=True).astype(float).to_numpy()
    pitch=d["low-high"].str.split("-",expand=True).astype(float).mean(axis=1).to_numpy()
    with np.load(OUT/"repr_reading.npz") as f:
        features=np.vstack([f[k] for k in d.rec_id])
    w=linear_fit()[0]
    cache=OUT/"spoken_matched.npy"
    if not cache.exists():
        spec=[]
        for k in d.rec_id:
            x,rate=sf.read(OUT/"libri"/(k+".wav"))
            _,z=analyze(resample(x,rate),FS)
            b=z[:,0:13]
            ix=np.linspace(0,len(b)-1,min(len(b),100)).astype(int)
            spec.append(np.column_stack([b[ix]@w,b[ix]@PROJ]))
        i,j=np.triu_indices(len(d),1)
        np.save(cache,[matched(spec[a],spec[b]) for a,b in zip(i,j)])
    return d,votes,pitch,features,np.load(cache)


def fit(x,y,train,penalty,positive=False):
    a=x[train]
    z=(x-a.mean(axis=0))/(a.std(axis=0)+1.e-6)
    b=z[train]
    tgt=y[train]-y[train].mean()
    reg=np.eye(len(b))*penalty*max(b.shape)
    beta=b.T@np.linalg.solve(b@b.T+reg,tgt)
    if positive:
        beta=np.maximum(0,beta)
    return z@beta+y[train].mean()


def run():
    d,votes,h,z,m=source()
    print("Scores per recording",votes.shape)
    other=(votes.sum(axis=1,keepdims=True)-votes)/3
    print("Individual vs other three mean absolute error",round(np.mean(abs(votes-other)),3))
    print("Individual score range median, >=2 points",np.median(np.ptp(votes,axis=1)),np.sum(np.ptp(votes,axis=1)>=2))
    y=votes.mean(axis=1)
    f=np.log2(d.app_hz.to_numpy())[:,None]
    x={"release":d.legacy.to_numpy()[:,None],"pitch":f,"cam":z[:,:192],
       "timbre":z[:,:384],"mel":z[:,384:]}
    a,b=np.triu_indices(len(d),1)
    seen=np.isfinite(m)
    print("Matched measurable",seen.sum(),"of",len(seen))
    a,b,m=a[seen],b[seen],m[seen]
    gap=y[a]-y[b]
    st=12*abs(f[a,0]-f[b,0])
    close=(st<=1)&(abs(h[a]-h[b])<=.75)
    modes={"all":np.ones(len(gap),bool),"similar pitch":close,"similar pitch, >=1":close&(abs(gap)>=1)}
    folds=np.random.default_rng(706).permutation(len(d))%10
    result={k:np.full(len(a),np.nan) for k in [*x,"pitch_cam","matched","switch"]}
    ranking={k:np.zeros(len(a)) for k in result}
    # Each endpoint is held out. Neither person contributes even indirectly
    # to the mapping between the acoustic scores and the mean listener gap.
    for r in range(10):
        for s in range(r,10):
            test=((folds[a]==r)&(folds[b]==s))|((folds[b]==r)&(folds[a]==s))
            train=(folds!=r)&(folds!=s)
            pairs=train[a]&train[b]
            estimates={}
            for name,v in x.items():
                estimates[name]=fit(v,y,train,.0001 if v.shape[1]==1 else .5,name=="release")
            # Leave pitch in its own term and predict only the residual with CAM++.
            residual=y-estimates["pitch"]
            estimates["pitch_cam"]=estimates["pitch"]+fit(x["cam"],residual,train,1)
            for name,v in estimates.items():
                result[name][test]=v[a[test]]-v[b[test]]
                ranking[name][test]=result[name][test]
            legacy=x["release"][a,0]-x["release"][b,0]
            ranking["release"][test]=legacy[test]
            for name,v in [("matched",m),("switch",np.where(st<=1,m,legacy))]:
                slope=max(0.,np.dot(gap[pairs],v[pairs])/np.dot(v[pairs],v[pairs]))
                result[name][test]=slope*v[test]
                ranking[name][test]=v[test]
    records=[]
    rng=np.random.default_rng(168)
    # Pairs share speakers. Resample speakers first and retain all cross-products.
    mult=rng.multinomial(len(y),np.full(len(y),1/len(y)),size=2500).astype("f")
    for mode,mask in modes.items():
        valid=mask&(gap!=0)
        weights=mult[:,a[mask]]*mult[:,b[mask]]
        for k,v in {**result,"no_change":np.zeros(len(a))}.items():
            assert np.isfinite(v).all()
            err=abs(gap-v)
            direction=ranking.get(k,v)*gap
            credit=(direction>0)+.5*(direction==0)
            gain=(abs(gap-result["release"])-err)[mask]
            ci=np.percentile((weights@gain)/weights.sum(axis=1),[2.5,97.5])
            records.append(dict(subset=mode,method=k,pairs=mask.sum(),rankable=valid.sum(),
                rank_pct=100*credit[valid].mean(),weighted_pct=100*np.average(credit[mask],weights=abs(gap[mask])),
                mae=err[mask].mean(),p90=np.percentile(err[mask],90),outside_half=np.maximum(err[mask]-.5,0).mean(),
                mae_gain=gain.mean(),low=ci[0],high=ci[1]))
    report=pd.DataFrame(records)
    print(report.round(3).to_string(index=False))
    report.to_csv(HERE/"accuracy-speech.csv",index=False,float_format="%.5f")


if __name__=="__main__":
    run()
