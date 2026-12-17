"""Prediction magnitude and ordering errors, with each test singer AND both songs excluded."""
from pathlib import Path
import numpy as np
import pandas as pd
from accuracy import raw, predictions, design, HERE, bootstrap
from acoustic import OUT


def load_repr(level):
    x={}
    for i in range(1,7):
        with np.load(OUT/f"repr_songs_{i}.npz") as f:
            for k in f.files:
                if k.endswith("_medium")==(level=="medium"):
                    x[k.split("_medium")[0]]=f[k]
    return x


def feature_sets(d,level,embedding=True):
    data,_=raw(level)
    def delta(mapping):
        return np.stack([mapping[a]-mapping[b] for a,b in zip(d.a,d.b)])
    # Pitch gap comes from each test input itself. No use of the original
    # recording when evaluating the perturbation.
    med=delta({k:np.median(x[:,1:],axis=0) for k,x in data.items()})
    st=12*med[:,-1]
    near=abs(st)<=1
    common=np.column_stack([d.release,d.matched,-med[:,13],-st])
    base={"release":common[:,0],"matched":common[:,1],"h12":common[:,2],
          "switch":np.where(near,d.matched,d.release)}
    # Large pitch separations may change the reliability of the spectral cues.
    # Sign reversal must give the same magnitude with the opposite sign.
    h=abs(st)/(abs(st)+1.5)
    features={"combined":common,"pitch_interaction":np.column_stack([common*(1-h[:,None]),common*h[:,None]])}
    detail={}
    for k,x in data.items():
        # Include quieter and more periodic frames separately.
        v=x[:,1:]
        strong=v[v[:,-2]>=np.median(v[:,-2])]
        q=np.percentile(v,[15,50,85],axis=0)
        detail[k]=np.r_[q[1],q[2]-q[0],np.median(strong,axis=0)]
    features["detail"]=delta(detail)
    if embedding:
        z=delta(load_repr(level))
        features["cam"]=z[:,:192]
        features["cam_change"]=z[:,:384]
        features["mel"]=z[:,384:]
    return base,features


def folds(d):
    persons=d.person.to_numpy()
    for (a,b),group in d.groupby(["song1","song2"]):
        valid=(~d.song1.isin([a,b])&~d.song2.isin([a,b])).to_numpy()
        for i in group.index:
            train=np.flatnonzero(valid&(persons!=persons[i]))
            assert len(train)==126 and i not in train
            yield i,train


def fit(train,testing,d):
    y=d.gap.to_numpy()
    raw_scores,x=train
    score,z=testing
    # Each design is standardized on training folds only. Regularization
    # relative to mean squared norm, so more dimensions get more shrinkage.
    pred={k:np.zeros(len(d)) for k in [*raw_scores,*x]}
    for i,t in folds(d):
        for k,r in raw_scores.items():
            # A single nonnegative multiplier per baseline to express dB
            # differences in human points. Retain the raw sign for ranking.
            scale=max(0., r[t]@y[t]/(r[t]@r[t]+1.e-10))
            pred[k][i]=scale*score[k][i]
        for k,a in x.items():
            s=np.sqrt(np.mean(a[t]**2,axis=0))+1.e-8
            f=a[t]/s
            test=z[k][i]/s
            lam=.5*max(len(t),f.shape[1])
            if f.shape[1] > len(t):
                alpha=np.linalg.solve(f@f.T+lam*np.eye(len(t)), y[t])
                pred[k][i]=(test@f.T)@alpha
            else:
                beta=np.linalg.solve(f.T@f+lam*np.eye(f.shape[1]), f.T@y[t])
                pred[k][i]=test@beta
    if "cam" in pred:
        pred["blend"]=(pred["cam"]+pred["mel"]+pred["pitch_interaction"])/3
    return pred,{**pred,**score}


def error_summary(d,pred,ranking):
    y=d.gap.to_numpy(copy=True)
    # Ratings were rounded in the source JSON. Treat exact rating ties as
    # zero difference and exclude them from direction accuracy.
    y[abs(y)<1.e-6]=0
    use=y!=0
    frame=d.copy()
    for k,x in ranking.items():
        frame[k]=x
    order=pd.DataFrame(bootstrap(frame.loc[use],list(ranking))).set_index("method")
    rng=np.random.default_rng(907)
    n=d.person.nunique()
    idx=rng.integers(n,size=(10000,n))
    def interval(x):
        cluster=pd.Series(x).groupby(d.person).mean().to_numpy()
        return np.percentile(cluster[idx].mean(axis=1),[2.5,97.5])
    result=[]
    for k,x in {**pred,"no_change":np.zeros(len(y))}.items():
        err=abs(x-y)
        gain=abs(pred["release"]-y)-err
        gl,gh=interval(gain)
        align=ranking.get(k,x)*y
        miss=(align<0).astype(float)+.5*(align==0)
        hard=abs(y)>=1
        direction_loss=abs(y)*miss
        old_loss=abs(y)*((ranking["release"]*y)<0)
        dl,dh=interval(old_loss-direction_loss)
        result.append(dict(method=k,accuracy=100*(1-miss[use].mean()),big=100*(1-miss[hard].mean()),
             weighted=100*(1-direction_loss.sum()/abs(y).sum()),loss=direction_loss.mean(),
             loss_gain_low=dl,loss_gain_high=dh,mae=err.mean(),mae_gain=gain.mean(),mae_gain_low=gl,mae_gain_high=gh,
             rmse=np.sqrt(np.mean(err**2)),p90=np.percentile(err,90),bias_size=np.mean(abs(x)),
             outside_half=np.maximum(err-.5,0).mean(),big_mae=err[hard].mean()))
    return pd.DataFrame(result).set_index("method").join(order[["low","high","diff_low","diff_high"]])


def main(embedding=True,levels=("clean","medium")):
    d=design()
    train=feature_sets(predictions(d,"clean"),"clean",embedding)
    for level in levels:
        test=train if level=="clean" else feature_sets(predictions(d,level),level,embedding)
        pred,ranking=fit(train,test,d)
        result=error_summary(d,pred,ranking)
        print(level,"test. Mean absolute true gap",round(d.gap.abs().mean(),3))
        print(result[["accuracy","big","weighted","loss","mae","rmse","p90","outside_half","big_mae"]].round(4).to_string())
        if embedding:
            result.to_csv(HERE/f"magnitude-{level}.csv",float_format="%.6f")


if __name__=="__main__":
    main()
