"""Do people respond to the tails of a delivery or its strongest passages?"""
from itertools import combinations
import numpy as np
import pandas as pd
from acoustic import OUT
from vowel_data import rows
from songs import labels,clips,corpus
from vowels import learn,transform
from same_voice import evaluate


def energy(data):
    path=OUT/"sd_level.npz"
    if not path.exists():
        levels={}
        for i in range(1,7):
            for info,x in clips(i):
                k=info["rec_id"]
                ix=np.round(data[k][:,0]*44100).astype(int)
                a=x[(ix[:,None]+np.arange(-880,880,4)).clip(0,len(x)-1)]
                levels[k]=10*np.log10(np.mean(a*a,axis=1)+1e-14)
        np.savez(path,**levels)
    with np.load(path) as src:
        return {k:src[k] for k in src.files}


def summaries():
    data=rows("songs")
    spec=transform(data,learn())
    levels=energy(data)
    scores={}
    for k,u in spec.items():
        level=levels[k]
        other=data[k][:,1:]
        pitch=other[:,-1]
        a=np.column_stack([u[:,[1,3,4]],-other[:,13:16],other[:,-2],-pitch])
        q=np.percentile(a,[10,50,90],axis=0)
        loud=level>=np.percentile(level,70)
        low=pitch<=np.percentile(pitch,30)
        steady=abs(np.gradient(pitch))<.035
        scores[k]=dict(median=q[1],upper=q[2],lower=q[0],range=q[2]-q[0],
                       loud=np.median(a[loud],axis=0),soft=np.median(a[~loud],axis=0),
                       low_notes=np.median(a[low],axis=0),steady=np.median(a[steady],axis=0),
                       dynamics=np.median(a[loud],axis=0)-np.median(a[~loud],axis=0))
    return scores


def test():
    r=labels().merge(corpus(),on="rec_id")
    scores=summaries()
    pairs=[]
    for person,g in r.groupby("singer"):
        for a,b in combinations(g.sort_values("song").itertuples(),2):
            pairs.append((person,a.song,b.song,a.thick-b.thick,
                          {k:v-scores[b.rec_id][k] for k,v in scores[a.rec_id].items()}))
    d=pd.DataFrame([p[:4] for p in pairs],columns=["who","song_a","song_b","gap"])
    X={k:np.stack([p[-1][k] for p in pairs]) for k in pairs[0][-1]}
    X["all"]=np.column_stack(list(X.values()))
    y=d.gap.to_numpy()
    names=list(X)
    # No held-out singer or either evaluated song contributes to the fit.
    # Select a feature set only inside each outer fold using the remaining data.
    predictions=np.empty((len(d),len(names)+1))
    choices=[]
    def ridge(x,train,targets):
        s=np.sqrt((x[train]**2).mean(axis=0))+1.e-10
        a=x[train]/s
        b=np.linalg.solve(a.T@a+.75*len(a)*np.eye(a.shape[1]),a.T@y[train])
        return (x[targets]/s)@b
    for (a,b),group in d.groupby(["song_a","song_b"]):
        eligible=(~d.song_a.isin([a,b])&~d.song_b.isin([a,b])).to_numpy()
        for i in group.index:
            train=eligible&(d.who.to_numpy()!=d.who[i])
            loss=np.zeros(len(names))
            for j,name in enumerate(names):
                x=X[name]
                predictions[i,j]=ridge(x,train,[i])[0]
                for fold in range(3):
                    validation=(d.who.to_numpy()%3)==fold
                    val=train&validation
                    loss[j]+=np.sum((y[val]-ridge(x,train&~validation,val))**2)
            choices.append(names[loss.argmin()])
            predictions[i,-1]=predictions[i,loss.argmin()]
    names=names+["nested"]
    d[names]=predictions
    print("Selected inside folds",pd.Series(choices).value_counts().to_dict())
    print("Mean absolute error, rating points. No change baseline",round(abs(y).mean(),3))
    print((d[names].sub(y,axis=0)).abs().mean().round(3).to_dict())
    evaluate(d[d.gap.abs()>1e-6],names,"Unseen singer and unseen songs")
    evaluate(d[d.gap.abs()>=1],names,"At least a point apart")


if __name__=="__main__":
    test()
