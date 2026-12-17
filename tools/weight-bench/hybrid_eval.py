"""Magnitude-calibrated relative estimator, including short-window and device checks."""
import numpy as np
import pandas as pd
from hybrid import augment, design, folds, source, fit, HERE
from confidence import load, targets, stats
from confidence_noise import LEVELS, degrade
from confidence_data import samples, DEVICES
from timbre_features import extract, session
from acoustic import FS, OUT, resample
from voice_frames import analyze
from vowels import linear_fit,PROJ
from compare_attempts import matched


def residual_model():
    d,y,_,z,_=source()
    labels=y.mean(axis=1)
    pitch=np.log2(d.app_hz.to_numpy())[:,None]
    target=labels-fit(pitch,labels,np.arange(len(y)),.0001)
    x=z[:,:192]
    scale=x.std(axis=0)+1.e-6
    v=(x-x.mean(axis=0))/scale
    w=v.T@np.linalg.solve(v@v.T+np.eye(len(v))*max(v.shape),target-target.mean())
    # No intercept is necessary for pair differences.
    return w/scale


def calibration(d,train):
    b=[augment(d,level)[0] for level in ("clean","medium")]
    y=d.gap.to_numpy()
    result=[]
    for i,t in train:
        scale=[]
        for k in ("release","switch","residual"):
            x=np.r_[b[0][k][t],b[1][k][t]]
            scale.append(max(0.,x@np.tile(y[t],2)/(x@x+1.e-10)))
        result.append((i,*scale))
    return pd.DataFrame(result,columns=["idx","legacy","adaptive","residual"]).set_index("idx").sort_index()


def predict(legacy,matched_delta,st,residual_delta,adapt_scale,residual_scale):
    # Positive means the first recording is estimated to sound thicker.
    acoustic=np.where(abs(st)<=1,matched_delta,legacy)
    return .5*(adapt_scale*acoustic+residual_scale*residual_delta)


def user_trials():
    d=design()
    c=calibration(d,[(0,np.arange(len(d)))]).iloc[0]
    print("Scale from all source material for application to independent clips",c.round(5).to_dict())
    reg=session()
    w=residual_model()
    pairs=load()
    for level in LEVELS:
        residuals={}
        pitch={}
        for key,x in samples():
            take,mic,_=key.rsplit("_",2)
            y=resample(degrade(x,level,DEVICES.index(mic),take,key),44100)
            residuals[key]=extract(y,reg)[:192]@w
            z=[analyze(part,FS)[1] for part in np.split(y,2)]
            pitch[key]=np.median(np.vstack(z)[:,-1])*12
        def dif(mapping):
            return np.array([mapping[f"{r.a}_{r.mic}_{r.section}"]-mapping[f"{r.b}_{r.mic}_{r.section}"]
                             for r in pairs.itertuples()])
        suffix="" if level=="clean" else "_"+level
        pairs["hybrid"+suffix]=predict(pairs["release"+suffix],pairs["matched"+suffix],
                                       dif(pitch),dif(residuals),c.adaptive,c.residual)
        print(level,"complete",flush=True)
    x=pairs.hybrid.to_numpy()
    summary=[]
    for case in ["fixed","other","mild","medium","strong","mic_only"]:
        field="hybrid_"+case if case in LEVELS else "hybrid"
        y=pairs[field].to_numpy()[targets(pairs,case)]
        assert np.isfinite(y).all()
        same=(x[:,None]*y>0).astype(float)
        row=stats(same,abs(y-x[:,None]),np.ones(len(x),bool))
        counts=np.histogram(100*same.mean(axis=1),[0,20,40,60,80,100])[0]
        summary.append(dict(case=case,**row,**{f"band{i}":v for i,v in enumerate(counts)}))
    df=pd.DataFrame(summary)
    print(df.round(3).to_string(index=False))
    df.to_csv(HERE/"hybrid-repeatability.csv",index=False,float_format="%.5f")
    pairs.to_csv(OUT/"private_hybrid.csv",index=False)


if __name__=="__main__":
    user_trials()
