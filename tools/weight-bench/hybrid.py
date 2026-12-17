"""Cross-song tests of a pitch-dependent combination and channel-augmented training."""
import numpy as np
from magnitude import design, feature_sets, predictions, folds, error_summary, HERE
from accuracy import ratings
from accuracy_speech import source,fit
from magnitude import load_repr
import pandas as pd


def speech_transfer(d,level):
    # Train once on another language/domain. Do not fit on the test singer.
    vi,y,_,representations,_=source()
    labels=y.mean(axis=1)
    f=np.log2(vi.app_hz.to_numpy())[:,None]
    train=np.arange(len(y))
    remaining=labels-fit(f,labels,train,.0001)
    features=load_repr(level)
    test=np.stack([features[k] for k in features])
    x=np.vstack([representations,test])[:,:192]
    results={}
    for name,target in [("cam_speech",labels),("residual",remaining)]:
        out=fit(x,target,train,1.)[len(y):]
        v=dict(zip(features,out))
        results[name]=(d.a.map(v)-d.b.map(v)).to_numpy()
    return results


def augment(d,level):
    p=predictions(d,level)
    b,z=feature_sets(p,level)
    st=abs(z["combined"][:,-1])
    for t in [.5,1.5,2.0]:
        b[f"switch{t}"]=np.where(st<=t,b["matched"],b["release"])
    # Continuous transition as a function of distance, independent of direction.
    a=1/(1+(st/1.0)**4)
    b["smooth"]=a*b["matched"]+(1-a)*b["release"]
    b.update(speech_transfer(d,level))
    return b,z["mel"]


def main():
    d=design()
    clean,noisy=[augment(d,level) for level in ("clean","medium")]
    y=d.gap.to_numpy()
    for level,(base,mel) in zip(["clean","medium"],[clean,noisy]):
        output={k:np.zeros(len(y)) for k in [*base,"aug_mel","smooth_mix","switch_mix","simple_mix","hybrid","robust"]}
        for i,t in folds(d):
            target=np.tile(y[t],2)
            for k in base:
                x=np.r_[clean[0][k][t],noisy[0][k][t]]
                slope=max(0.,x@target/(x@x+1.e-10))
                output[k][i]=slope*base[k][i]
            # Standardize inside the fold. Strong shrinkage to limit overreaction
            # to microphone coloration and to ambiguous differences in the labels.
            x=np.vstack([clean[1][t],noisy[1][t]])
            std=np.sqrt((x*x).mean(axis=0))+1.e-8
            x/=std
            beta=np.linalg.solve(x.T@x+len(x)*2*np.eye(x.shape[1]),x.T@target)
            output["aug_mel"][i]=mel[i]/std@beta
        # Compare these fairly to baseline models fitted with the same augmentation.
        for mode in ["smooth","switch"]:
            output[mode+"_mix"]=.5*output[mode]+.25*output["h12"]+.25*output["aug_mel"]
        output["simple_mix"]=.7*output["switch"]+.3*output["h12"]
        # Two independent speech-derived directions. Half weight to each
        # after fitting only their conversion to the target rating scale.
        output["hybrid"]=.5*output["switch"]+.5*output["residual"]
        output["robust"]=.5*output["residual"]+.25*output["smooth"]+.25*output["h12"]
        rank={**output,**base}
        report=error_summary(d,output,rank)
        print(level)
        print(report[["accuracy","big","weighted","loss","mae","rmse","p90","outside_half","big_mae"]].round(4).to_string())
        report.to_csv(HERE/f"hybrid-{level}.csv",float_format="%.6f")
        ready=d[d.gap.abs()>1.e-6].copy()
        cols=["release","matched","switch","smooth","switch_mix","simple_mix","residual","hybrid","robust"]
        for k in cols:
            ready[k]=rank[k][ready.index]
        freq=pd.DataFrame(ratings(ready,level,cols))
        freq.to_csv(HERE/f"hybrid-distribution-{level}.csv",index=False,float_format="%.4f")


if __name__=="__main__":
    main()
