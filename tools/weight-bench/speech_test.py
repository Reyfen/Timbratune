"""Direct speech rating differences under clean and simulated conditions, including disagreement."""
import numpy as np
import pandas as pd
from accuracy_speech import fit,source,HERE,OUT


def run():
    d,votes,subjective,z,_=source()
    labels=votes.mean(axis=1)
    f=np.log2(d.app_hz.to_numpy())[:,None]
    with np.load(OUT/"repr_noisy_vi.npz") as file:
        noisy=np.stack([file[k][:192] for k in d.rec_id])
    altered=pd.read_csv(OUT/"noisy_vi.csv").set_index("rec_id").loc[d.rec_id]
    pitch=np.vstack([f,np.log2(altered.app_hz.to_numpy())[:,None]])
    x=np.vstack([z[:,:192],noisy])
    old=np.r_[d.legacy.to_numpy(),altered.legacy.to_numpy()][:,None]
    assert np.isfinite(old).all() and np.isfinite(pitch).all()
    n=len(d)
    a,b=np.triu_indices(n,1)
    true=labels[a]-labels[b]
    # Give pairs with more rater disagreement a wider tolerance. The band's
    # half-width is the descriptive standard error of the difference of two
    # independent four-vote means. No independence is assumed for inference.
    var=votes.var(axis=1,ddof=1)/votes.shape[1]
    tol=np.sqrt(var[a]+var[b])
    close=(abs(f[a,0]-f[b,0])*12<=1)&(abs(subjective[a]-subjective[b])<=.75)
    groups={"all":np.ones(len(a),bool),"similar pitch":close,
            "similar pitch >=1":close&(abs(true)>=1),"gap above disagreement":abs(true)>tol}
    folds=np.random.default_rng(706).permutation(n)%10
    scores={}
    for i in range(10):
        for j in range(i,10):
            mask=((folds[a]==i)&(folds[b]==j))|((folds[b]==i)&(folds[a]==j))
            t=np.flatnonzero((folds!=i)&(folds!=j))
            # Fit only the unaltered recording from each training speaker.
            base=fit(pitch,labels,t,.0001)
            residual=fit(x,labels-base[:n],t,1.)
            estimates=dict(release=fit(old,labels,t,.0001,True),pitch=base,
                           cam=fit(x,labels,t,.5),residual=residual,pitch_cam=base+residual)
            for k,v in estimates.items():
                scores.setdefault(k,np.zeros((2,len(a))))
                for s in (0,1):
                    scores[k][s,mask]=v[a[mask]+n*s]-v[b[mask]+n*s]
    records=[]
    rng=np.random.default_rng(168)
    mult=rng.multinomial(n,np.full(n,1/n),size=2000).astype("f")
    for group,mask in groups.items():
        rank=mask&(true!=0)
        weights=mult[:,a[mask]]*mult[:,b[mask]]
        for s,level in enumerate(["clean","medium"]):
            for k,val in scores.items():
                prediction=val[s]
                ordering=prediction if k!="release" else old[a+n*s,0]-old[b+n*s,0]
                correct=ordering*true>0
                error=abs(prediction-true)
                gain=(abs(scores["release"][s]-true)-error)[mask]
                ci=np.percentile(weights@gain/weights.sum(axis=1),[2.5,97.5])
                records.append(dict(level=level,subset=group,method=k,n=mask.sum(),rankable=rank.sum(),
                    correct=correct[rank].sum(),pct=100*correct[rank].mean(),mae=error[mask].mean(),
                    p90=np.percentile(error[mask],90),beyond_band=np.maximum(error-tol,0)[mask].mean(),
                    avg_abs_gap=abs(prediction[mask]).mean(),true_abs_gap=abs(true[mask]).mean(),
                    mae_gain=gain.mean(),low=ci[0],high=ci[1]))
    report=pd.DataFrame(records)
    print("Median disagreement band",round(np.median(tol),3))
    print(report.round(3).to_string(index=False))
    report.to_csv(HERE/"speech-test.csv",index=False,float_format="%.5f")


if __name__=="__main__":
    run()
