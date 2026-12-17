"""Match nearby sung pitches without pitch-targeting by the user. Test entirely new singers."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from songs import corpus,labels
from vowels import learn,transform
from vowel_data import rows
from same_voice import evaluate
from contact_test import dataset,fit


def close_frames(a,b):
    # symmetrize matches to avoid the choice of baseline driving the answer
    pitch=abs(a[:,-1,None]-b[:, -1])*12
    dist=cdist(a[:,5:-3],b[:,5:-3],"sqeuclidean")
    cost=dist+100*pitch**2
    cost[pitch>1]=np.inf
    def directed(x,y,m):
        j=m.argmin(axis=1)
        good=m.min(axis=1)
        ok=np.isfinite(good)
        if ok.sum()<10 or len(set(j[ok]))<5:
            return np.full(5,np.nan),ok.mean()
        selected=good<=np.median(good[ok])
        diff=x[selected]-y[j[selected]]
        return np.median(diff[:,[1,3,4,-3,-2]],axis=0),ok.mean()
    left,u=directed(a,b,cost)
    right,v=directed(b,a,cost.T)
    return (left-right)*.5,min(u,v)


def collect(model,egg):
    frames=rows("songs")
    spec=transform(frames,model)
    z={}
    for k,f in frames.items():
        ix=np.linspace(0,len(f)-1,min(len(f),350)).astype(int)
        x=f[ix,1:]
        z[k]=np.column_stack([spec[k][ix],-x[:,13],egg.predict(x),x[:,-1]])
    r=labels().merge(corpus(),on="rec_id")
    result=[]
    for person,g in r.groupby("singer"):
        for a,b in combinations(g.sort_values("song").itertuples(),2):
            x,y=z[a.rec_id],z[b.rec_id]
            d,u=close_frames(x,y)
            v=np.median(x,axis=0)-np.median(y,axis=0)
            result.append(dict(who=person,song1=a.song,song2=b.song,
                               gap=a.thick-b.thick,thin=b.thin-a.thin,
                               st=12*np.log2(a.app_hz/b.app_hz),overlap=u,
                               wide=d[0],linear=d[1],shape=d[2],h12=d[3],contact=d[4],
                               legacy=a.legacy-b.legacy,plain=v[3],no_match=v[-3],
                               strength=v[-2],pitch=-v[-1]))
    return pd.DataFrame(result)


def predict(df,cols,hold_songs=False):
    # Pair differences train a zero-intercept ridge. No self-labels in a fold.
    out=pd.Series(index=df.index,dtype=float)
    by=["who","song1","song2"] if hold_songs else ["who"]
    for _,test in df.groupby(by):
        train=df[df.who!=test.who.iloc[0]]
        if hold_songs:
            omit=[test.song1.iloc[0],test.song2.iloc[0]]
            train=train[~(train.song1.isin(omit)|train.song2.isin(omit))]
        x=train[cols].to_numpy()
        scale=np.sqrt(np.mean(x*x,axis=0))+1.e-10
        x=x/scale
        beta=np.linalg.solve(x.T@x + np.eye(len(cols))*len(x)*.25,x.T@train.gap.to_numpy())
        out.loc[test.index]=(test[cols].to_numpy()/scale)@beta
    return out


if __name__=="__main__":
    egg=fit(dataset())
    egg.n_jobs=1
    data=collect(learn(),egg)
    print("330 possibilities, pitch overlap minimum per pair",data.overlap.quantile([.1,.5,.9]).round(3).to_list())
    df=data.dropna().copy()
    for name,cols in [("plain_fit",["legacy","plain","pitch"]),
                      ("match_fit",["legacy","linear","shape","pitch"]),
                      ("with_h12",["legacy","linear","shape","pitch","h12"]),
                      ("with_contact",["legacy","linear","shape","pitch","h12","contact"])]:
        df[name]=predict(df,cols)
    df["new_songs"]=predict(df,["legacy","linear","shape","pitch","h12","contact"],True)
    cols=["legacy","wide","linear","shape","h12","contact","plain_fit","match_fit",
          "with_h12","with_contact","new_songs"]
    valid=df[df.gap.abs()>1e-6]
    evaluate(valid,cols,"Non-tied responses")
    evaluate(valid[valid.gap*valid.thin>1e-6],cols,"Both opposite descriptors agree")
    evaluate(valid[valid.st.abs()>1],cols,"More than one semitone apart")
    evaluate(valid[valid.gap.abs()>=1],cols,"One rating point or more")
