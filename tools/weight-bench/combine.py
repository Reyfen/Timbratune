"""Learn an antisymmetric comparison on artificial changes. Test outside the simulator."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from acoustic import BANDS, inventory
from vowels import METHODS, learn, transform, compare
from trials import modes
from vowel_data import rows
from songs import labels

ADDED=["local_linear","local_wide","local_shape","h12","h24","strength","pitch"]
ALL=METHODS+ADDED


def cue(a,b,ar,br):
    # Include within-vowel comparisons in both spectral estimators.
    d=compare(a,b)
    if not np.isfinite(d).all():
        return np.full(len(ALL),np.nan)
    dist=cdist(a[:,5:],b[:,5:],"sqeuclidean")
    def nearest(u,v,du,dv,m):
        select=m.min(axis=1)<=np.quantile(m.min(axis=1),.67)
        j=m.argmin(axis=1)
        # Match using timbre shape only. Never leak intended pitch or input ID.
        x=np.column_stack([u[:,[3,1,4]],du[:,[14,15,-2,-1]]])
        y=np.column_stack([v[:,[3,1,4]],dv[:,[14,15,-2,-1]]])
        return np.mean((x-y[j])[select],axis=0)
    return np.r_[d,.5*(nearest(a,b,ar,br,dist)-nearest(b,a,br,ar,dist.T))]


def stress(name,model):
    raw=rows(name)
    z=transform(raw,model)
    results=[]
    for key,a in z.items():
        person,case,mic,direction,tilt=key.split("_")
        if case=="start":
            continue
        base=f"{person}_start_ref_0_0"
        results.append((int(person),case,int(direction),mic=="ref",int(tilt),
                        *cue(a,z[base],raw[key],raw[base])))
    return pd.DataFrame(results,columns=["person","case","direction","same","tilt"]+ALL)


def fit(train):
    # Direction must reverse when two clips are swapped. No intercepts or personal offsets.
    # Fit only same-mic differences. No song, coach or individual ratings in training.
    train=train[train.same].dropna()
    weights={}
    for name,cols in [("blend",ALL[:8]),("plus",ALL)]:
        x=train[cols].to_numpy()
        scale=np.sqrt(np.mean(x*x,axis=0))
        x=x/scale
        beta=np.linalg.solve(x.T@x + np.eye(len(cols))*len(x)*.04,x.T@train.tilt.to_numpy())
        weights[name]=pd.Series(beta/scale,index=cols)
    return pd.DataFrame(weights).fillna(0)


def add(df,w):
    df=df.copy()
    df[w.columns]=df[ALL]@w
    return df


def report(s,cols,gate):
    stable=s[s.tilt==0][cols]
    changed=s[s.tilt.abs()==8]
    aligned=changed[cols].mul(np.sign(changed.tilt),axis=0)
    print("available",len(stable),len(aligned))
    print(pd.DataFrame(dict(gate=gate,drift=stable.abs().median(),response=aligned.median(),
          alert=(stable.abs()>gate).mean(),correct=(aligned>gate).mean(),wrong=(aligned< -gate).mean())).round(3))


def audio_check(model,w,cols):
    def measure(r,z,a,b):
        return cue(z[a],z[b],r[a],r[b])
    raw=rows("songs")
    raw={k:x[np.linspace(0,len(x)-1,180).astype(int)] for k,x in raw.items()}
    z=transform(raw,model)
    trials=[]
    for _,g in labels().groupby("singer"):
        for a,b in combinations(g.itertuples(),2):
            trials.append((a.thick-b.thick,*measure(raw,z,a.rec_id,b.rec_id)))
    df=add(pd.DataFrame(trials,columns=["gap"]+ALL),w)
    df=df[df.gap.abs()>1e-6]
    print("Human thickness agreement",len(df),(df[cols].mul(np.sign(df.gap),axis=0)>0).mean().round(3).to_dict())

    raw=rows("sing")
    z=transform(raw,model)
    v=modes(inventory()).query("device=='behringer_b5'").dropna(subset=["tier"])
    trials=[]
    for _,g in v.groupby(["singer","vowel","note","nominal_mode"]):
        for a,b in combinations(g.itertuples(),2):
            if a.tier!=b.tier:
                trials.append((a.tier-b.tier,*measure(raw,z,a.rec_id,b.rec_id)))
    df=add(pd.DataFrame(trials,columns=["gap"]+ALL),w).dropna()
    print("Coach agreement",len(df),(df[cols].mul(np.sign(df.gap),axis=0)>0).mean().round(3).to_dict())


if __name__=="__main__":
    model=learn()
    weights=fit(stress("stress_train",model))
    print(weights.round(3))
    cols=["wide","shape","matched","blend","plus"]
    df=add(stress("stress_test",model),weights)
    print("Missing",df.isna().any(axis=1).sum(),"of",len(df))
    df=df.dropna()
    for case in ["repeat","different"]:
        dev=df[(df.person<=70)&df.same&(df.tilt==0)&(df.case==case)]
        gate=dev[cols].abs().quantile(.90)
        for same in [True,False]:
            s=df[(df.person>70)&(df.same==same)&(df.case==case)]
            print(case,"same mic" if same else "changed mic")
            report(s,cols,gate)
    audio_check(model,weights,cols)
