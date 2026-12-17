"""Directional errors under deliberately independent pitch, envelope and slope changes."""
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from trials import apply, table, MID, modes, microphone, pairs
from acoustic import inventory, BANDS
from validate import selected

KEY = ["person","size","semitones","tilt"]


def train(d, modes_dev, cols, penalty):
    # Learn a difference. All speakers contribute counterfactuals of one phrase.
    x = d[cols]
    x = (x-x.groupby(d.person).transform("mean")).to_numpy()
    y = -d.tilt.to_numpy()
    m = microphone(modes_dev,cols).to_numpy()
    p = np.eye(len(cols))-1/len(cols)
    cov = x.T@x/len(x)+penalty*(m.T@m/len(m))
    b = p@np.linalg.solve(p@cov@p + 2*np.eye(len(cols)),p@(x.T@y/len(x)))
    return pd.Series(b,index=cols)


def breakdown(d, names, scale=None):
    s = d.set_index(KEY)[names]
    # Scale each score by its median response to 8 dB of true shelf change.
    step = (s.xs(-8,level="tilt")-s.xs(8,level="tilt"))/2
    if scale is None:
        scale = step.median()
    print("8 dB shelf response",step.median().round(2).to_list())
    for axis,left,right in [("size",.84,1.19),("semitones",-9,9)]:
        delta = (s.xs(left,level=axis)-s.xs(right,level=axis)).dropna()
        print(axis,len(delta),"median abs / response", (delta.abs().median()/scale).round(2).to_list())
    center = d[(d["size"]==1)&(d.semitones==0)&(d.tilt==0)].set_index("person")[names]
    diff = d[names] - center.reindex(d.person).set_axis(d.index)
    large = (d["size"]!=1)&(d.semitones!=0)
    for title,mask in [("changed",large&(d.tilt!=0)),("unchanged",large&(d.tilt==0))]:
        a = diff[mask].dropna()/scale
        print(title,len(a))
        if title=="changed":
            sign = a.mul(-np.sign(d.loc[a.index,"tilt"]),axis=0)
            print("  right direction", (sign>0).mean().round(3).to_list())
            print("  wrong direction below -0.5", (sign<-.5).mean().round(3).to_list())
            print("  over 1.5x", (sign>1.5).mean().round(3).to_list())
        else:
            print("  false moves beyond 0.5", (a.abs()>.5).mean().round(3).to_list())


    return scale


if __name__=="__main__":
    d = table("swings").dropna(subset=BANDS)
    v = modes(inventory())
    x = d[d.person<=48]
    models = selected()
    for name,cols,k in [("wide",BANDS,0),("shelf",MID,0),("stable",MID,2)]:
        models[name] = train(x,v[v.singer<=2],cols,k)
    forest = ExtraTreesRegressor(n_estimators=60,min_samples_leaf=6,random_state=2026)
    forest.fit(x[MID],-x.tilt)
    names = ["middle"]+list(models)+["trees"]
    d = apply(d,models)
    d["trees"] = forest.predict(d[MID])
    print("Scores",names)
    print("Validation, speakers 49-70")
    scale = breakdown(d[d.person.between(49,70)],names)
    print("Held out, speakers 71-107")
    breakdown(d[d.person>70],names,scale)
    real = apply(v[v.singer==4].dropna(subset=BANDS),models)
    real["trees"] = forest.predict(real[MID])
    gap = pairs(real,names)
    print("S4 neutral minus full, order", (gap>0).mean().round(3).to_list())
    print("S4 median mic difference / median gap",
          (microphone(real,names).abs().median()/gap.median().abs()).round(2).to_list())
    print(pd.DataFrame(models).round(3).to_string())
