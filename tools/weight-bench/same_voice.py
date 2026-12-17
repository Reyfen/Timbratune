"""Repeated human ratings. Keep whole people together, including all their trials."""
from itertools import combinations
import numpy as np
import pandas as pd
from songs import corpus,labels
from contact_test import dataset,fit
from vowels import METHODS,learn,transform,compare
from vowel_data import rows
from trials import modes,inventory

# A larger value predicts greater thickness or more metal.
CUES=METHODS+["less_h12","contact","lower_pitch"]


def prepare(group,model,egg):
    frames=rows(group)
    spectral=transform(frames,model)
    # Summaries over exactly the audio-only frames. Don't transfer laryngograph
    # readings to these recordings; the auxiliary model has no sensor at inference.
    keys=list(frames)
    lens=[len(frames[k]) for k in keys]
    data=np.vstack(list(frames.values()))[:,1:]
    contact=egg.predict(data)
    mat=np.column_stack([-data[:,13],contact,-data[:,-1]])
    other={k:np.median(part,axis=0) if len(part) else np.full(3,np.nan)
           for k,part in zip(keys,np.split(mat,np.cumsum(lens)[:-1]))}
    return spectral,other


def delta(a,b,z,cues):
    # Uniformly retain at most 180 evenly spaced frames per song for matching.
    def thin(x):
        return x[np.linspace(0,len(x)-1,180).astype(int)] if len(x)>180 else x
    return dict(zip(CUES,np.r_[compare(thin(z[a]),thin(z[b])),cues[a]-cues[b]]))


def evaluate(df,cols,title):
    print(title,len(df),"pairs",df.who.nunique(),"singers")
    if len(df)==0:
        return
    sign=df[cols].mul(np.sign(df.gap),axis=0)
    good=(sign>0).astype(float)+.5*(sign==0)
    # Cluster bootstrap over singers, retaining the actual pairs in each cluster.
    total=good.groupby(df.who).sum()
    n=good.groupby(df.who).size()
    rng=np.random.default_rng(42)
    idx=rng.integers(len(n),size=(3000,len(n)))
    draws=total.to_numpy()[idx].sum(axis=1)/n.to_numpy()[idx].sum(axis=1)[:,None]
    lo,hi=np.percentile(draws,[2.5,97.5],axis=0)
    print(pd.DataFrame(dict(agreement=good.mean(),low=lo,high=hi,
                            macro=good.groupby(df.who).mean().mean())).round(3).to_string())


def songs(model,egg):
    z,cues=prepare("songs",model,egg)
    records=labels().merge(corpus(),on="rec_id",validate="one_to_one")
    assert len(records)==132
    rows=[]
    for person,g in records.groupby("singer"):
        for a,b in combinations(g.sort_values("song").itertuples(),2):
            rows.append(dict(who=person,song_a=a.song,song_b=b.song,gap=a.thick-b.thick,
                             legacy=a.legacy-b.legacy,st=12*np.log2(a.app_hz/b.app_hz),
                             **delta(a.rec_id,b.rec_id,z,cues)))
    df=pd.DataFrame(rows)
    print("330 pairs. Missing or tied labels",df.isna().any(axis=1).sum(),(df.gap.abs()<1e-6).sum())
    df=df.dropna().query("abs(gap)>1e-6")
    cols=["legacy"]+CUES
    evaluate(df,cols,"All")
    evaluate(df[df.gap.abs()>=1],cols,"At least one rating point apart")
    evaluate(df[df.st.abs()<=1],cols,"Within one measured semitone")
    print("Median absolute rating difference",df.gap.abs().median())
    print("Median per-singer SD across songs",records.groupby("singer").thick.std().median())
    return df


def coach(model,egg):
    z,cues=prepare("sing",model,egg)
    v=modes(inventory()).query("device=='behringer_b5'").dropna(subset=["tier"])
    trials=[]
    groups=0
    for (who,vowel,note,intent),g in v.groupby(["singer","vowel","note","nominal_mode"]):
        if g.tier.nunique()<2:
            continue
        groups+=1
        for a,b in combinations(g.itertuples(),2):
            if a.tier==b.tier:
                continue
            trials.append(dict(who=who,vowel=vowel,note=note,intent=intent,gap=a.tier-b.tier,
                               **delta(a.rec_id,b.rec_id,z,cues)))
    d=pd.DataFrame(trials)
    print("Coach groups",groups,"pairs available",len(d))
    d=d.dropna()
    evaluate(d,CUES,"Expert changed category despite same requested mode")
    print("Agreement by singer")
    print((d[CUES].mul(np.sign(d.gap),axis=0)>0).groupby(d.who).mean().round(3).to_string())
    return d


if __name__=="__main__":
    model=learn()
    egg=fit(dataset())
    egg.n_jobs=1
    songs(model,egg)
    coach(model,egg)
