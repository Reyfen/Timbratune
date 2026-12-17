"""Remove vowel coloration without teaching the estimator to erase spectral tilt."""
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from scipy.spatial.distance import cdist
from acoustic import BANDS, CUTS
from virtual_mics import get_weights
from practice import fit_phrase
from trials import table, modes, inventory
from vowel_data import rows

# Approximate response of each band to a smooth high shelf. Project it out of
# the *nuisance* predictors, so the model cannot directly regress it away.
CENTER=np.sqrt(np.array(CUTS[:-1])*np.array(CUTS[1:]))
SHELF=1/(1+(1850/CENTER)**4)
P=np.column_stack([np.ones(len(BANDS)),SHELF])
PROJ=np.eye(len(BANDS))-P@np.linalg.pinv(P)
METHODS=["wide","words","linear","shape","matched"]


def linear_fit():
    data=rows("train")
    ids=np.concatenate([np.repeat(int(key.split("_")[1][1:]),len(z)) for key,z in data.items()])
    x=np.vstack(list(data.values()))[:,1:1+len(BANDS)]
    # Penalize frame-to-frame scatter within each speaker, preserving the shelf.
    within=x.copy()
    for person in np.unique(ids):
        mask=ids==person
        within[mask]-=x[mask].mean(axis=0)
    cov=np.cov(within.T)+np.eye(x.shape[1])*8
    inv=np.linalg.solve(cov,P)
    weights=inv@np.linalg.solve(P.T@inv,[0,1])
    assert np.allclose(weights@P,[0,1])
    return weights,x,within


def learn():
    candidates=get_weights()
    candidates.update(fit_phrase(table("swings"),table("phrases"),modes(inventory())))
    # Orient all signals to increase with more high-frequency energy. Normalize
    # to unit sensitivity to the *same* taper, not to the observed test spread.
    base={k:w.to_numpy()/(w.to_numpy()@SHELF) for k,w in candidates.items() if k in ["words","wide"]}
    base["linear"],x,within=linear_fit()
    target=within@base["linear"]
    tree=ExtraTreesRegressor(n_estimators=50,min_samples_leaf=55,max_features=.8,
                             random_state=248,n_jobs=4).fit(x@PROJ,target)
    tree.n_jobs=1
    assert np.allclose(PROJ@SHELF,0,atol=1e-10)
    return base,tree


def transform(data,model):
    base,tree=model
    keys=list(data)
    mat=np.vstack([data[k] for k in keys])
    x=mat[:,1:1+len(BANDS)]
    z=x@PROJ
    scores=np.column_stack([x@base[k] for k in METHODS[:3]])
    clean=scores[:,2]-tree.predict(z)
    # Keep common shape features for matching only. No raw dB offsets.
    y=np.column_stack([mat[:,0],scores,clean,z])
    return dict(zip(keys,np.split(y,np.cumsum([len(data[k]) for k in keys])[:-1])))


def compare(a,b):
    # Compare like-shaped frames across attempts. Symmetric nearest matching,
    # trim the least similar third in each direction and report median changes.
    if min(len(a),len(b))<8:
        return np.full(len(METHODS),np.nan)
    direct=np.median(a[:,1:5],axis=0)-np.median(b[:,1:5],axis=0)
    dist=cdist(a[:,5:],b[:,5:],"sqeuclidean")
    def nearest(u,v,d):
        j=d.argmin(axis=1)
        keep=d.min(axis=1)<=np.quantile(d.min(axis=1),.67)
        return np.median((u[:,3]-v[j,3])[keep])
    matched=.5*(nearest(a,b,dist)-nearest(b,a,dist.T))
    return np.r_[direct,matched]


def vowels(model):
    data=transform(rows("hil"),model)
    recs=[(k.split("_")[1],k.split("_")[2],*np.median(z[:,1:5],axis=0))
          for k,z in data.items() if len(z)>=4]
    df=pd.DataFrame(recs,columns=["speaker","vowel"]+METHODS[:4])
    print("Hillenbrand usable nuclei",len(df),df.speaker.nunique())
    for name in METHODS[:4]:
        centered=df[name]-df.groupby("speaker")[name].transform("mean")
        offsets=centered.groupby(df.vowel).mean()
        print(name,"median within-person SD",round(df.groupby("speaker")[name].std().median(),2),
              "vowel mean range",round(np.ptp(offsets.to_numpy()),2),
              "lowest / highest",offsets.idxmin(),offsets.idxmax())


def unseen(model):
    clips=rows("cropped")
    old=table("vf_baseline").dropna(subset=BANDS).set_index(["key","seconds"])
    old["prior"]=old[BANDS].to_numpy()@model[0]["wide"]
    results=[]
    for seconds in [2,4,8]:
        z=transform({k.rsplit("_",1)[0]:x for k,x in clips.items() if k.endswith("_"+str(seconds))},model)
        for key,a in z.items():
            who=int(key.split("_")[1][1:])
            stem,num,style,tilt=key.rsplit("_",3)
            alt=f"{stem}_{16+(int(num)-15)%6}_{style}_0"
            b=z[alt]
            prior=old.prior.get((key,seconds),np.nan)-old.prior.get((alt,seconds),np.nan)
            results.append((who,int(tilt),seconds,prior,*compare(a[a[:,0]<=seconds],b[b[:,0]<=seconds])))
    df=pd.DataFrame(results,columns=["who","tilt","seconds","prior"]+METHODS).dropna()
    for sec in [2,4,8]:
        cols=["prior"]+METHODS
        s=df[df.seconds==sec]
        dev=s[s.who<=70]
        hold=s[s.who>70]
        # Fixed development limit for each method and duration.
        gate=dev[dev.tilt==0][cols].abs().quantile(.90)
        same=hold[hold.tilt==0][cols]
        shifted=hold[hold.tilt!=0]
        aligned=shifted[cols].mul(np.sign(shifted.tilt),axis=0)
        print(sec,"seconds usable",len(same),len(shifted),"of 222,444")
        print(pd.DataFrame(dict(gate=gate,drift=same.abs().median(),response=aligned.median(),
             normalized=same.abs().median()/aligned.median(),false=(same.abs()>gate).mean(),
             correct=(aligned>gate).mean(),wrong=(aligned< -gate).mean())).round(3))
        # Paired bootstrap by held-out speaker. Keep repeated utterances together.
        clean=hold[hold.tilt==0]
        participants=np.unique(clean.who)
        rng=np.random.default_rng(907)
        batch=rng.choice(participants,(1500,len(participants)))
        for method in ["linear","shape","matched"]:
            gap=(clean.prior.abs()-clean[method].abs()).groupby(clean.who).mean()
            effect=gap.reindex(batch.ravel()).to_numpy().reshape(batch.shape).mean(axis=1)
            print(method,"mean absolute drift reduction over prior, speaker bootstrap",
                  np.percentile(effect,[2.5,50,97.5]).round(2))


if __name__=="__main__":
    model=learn()
    print("Fitted linear weights",model[0]["linear"].round(3))
    vowels(model)
    unseen(model)
