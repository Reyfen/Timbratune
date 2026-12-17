"""Would changing just the assignment of the vowels reverse an apparent success?"""
from itertools import combinations
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor
from vowel_data import rows
from vowels import learn, transform
from songs import labels
from trials import inventory, modes
from same_voice import evaluate
from voice_frames import COLUMNS

GROUP=["singer","note","vowel"]
SCORES=["wide","shape","less_h12","balanced_bands","balanced_all"]


def features(source,model):
    frames=rows(source)
    z=transform(frames,model)
    recs=[(key,*np.median(x[:,1:],axis=0),*np.median(z[key][:,[1,4]],axis=0))
          for key,x in frames.items() if len(x)>=8]
    df=pd.DataFrame(recs,columns=["rec_id"]+COLUMNS+["wide","shape"])
    df["less_h12"]=-df.h12
    return df


def train(d,cols):
    # Equal weight to both categories within singer x note x vowel,
    # regardless of how often the performer hit either one.
    parts=[]
    for lo,hi in combinations([0,1,2],2):
        x=d[d.tier.isin([lo,hi])]
        both=x.groupby(GROUP).tier.transform("nunique")==2
        q=x[both].copy()
        q["weight"]=1/q.groupby(GROUP+["tier"]).tier.transform("size")
        parts.append(q)
    pool=pd.concat(parts)
    reg=ExtraTreesRegressor(n_estimators=120,min_samples_leaf=6,max_features=.65,
                            random_state=861,n_jobs=2)
    return reg.fit(pool[cols],pool.tier,sample_weight=pool.weight)


def predictions():
    model=learn()
    v=modes(inventory()).query("device=='behringer_b5'").dropna(subset=["tier"])
    d=v[GROUP+["nominal_mode","rec_id","tier"]].merge(features("sing",model),on="rec_id")
    sd=labels().merge(features("songs",model),on="rec_id")
    for score,cols in [("balanced_bands",COLUMNS[:13]),("balanced_all",COLUMNS)]:
        other=[]
        for i in d.singer.unique():
            test=d.singer==i
            reg=train(d[~test],cols)
            d.loc[test,score]=reg.predict(d[test][cols])
            other.append(reg.predict(sd[cols]))
        sd[score]=np.mean(other,axis=0)
    return d,sd


def swap(d):
    # Crossover design. Compare both assignments for exactly the same two vowels.
    # Average repeats within a cell, so each complete block has one vote.
    s=d.groupby(GROUP+["tier"])[SCORES].mean().reset_index()
    result=[]
    for (who,note),q in s.groupby(["singer","note"]):
        scores={(r.vowel,r.tier):r[SCORES].to_numpy(dtype=float) for _,r in q.iterrows()}
        for a,b in combinations(sorted(q.vowel.unique()),2):
            for lo,hi in combinations([0,1,2],2):
                if not all((v,t) in scores for v in [a,b] for t in [lo,hi]):
                    continue
                x,y=scores[a,hi],scores[b,hi]
                u,v=scores[a,lo],scores[b,lo]
                for i,k in enumerate(SCORES):
                    result.append((who,hi-lo,k,x[i]>u[i] and y[i]>v[i],
                                   x[i]>v[i] and y[i]>u[i],(x[i]>v[i])!=(y[i]>u[i])))
    out=pd.DataFrame(result,columns=["singer","step","method","both_same","both_swapped","flips"])
    print("Crossover blocks",len(out)//len(SCORES),"overlap within singers")
    print(out.groupby(["step","method"]).agg(n=("singer","size"),same=("both_same","mean"),
        swapped=("both_swapped","mean"),flips=("flips","mean")).round(3))
    print("Both assignments correct per singer")
    print(out.groupby(["singer","method"]).both_swapped.mean().unstack().round(3).to_string())


def agreement(d,keys,col,title):
    pairs=[]
    for _,q in d.groupby(keys):
        for i,j in combinations(q.index,2):
            gap=d.at[i,col]-d.at[j,col]
            if abs(gap)>1e-6:
                delta=d.loc[i,SCORES].to_numpy(dtype=float)-d.loc[j,SCORES].to_numpy(dtype=float)
                pairs.append((d.at[i,"singer"],gap,*delta))
    cases=pd.DataFrame(pairs,columns=["who","gap"]+SCORES)
    evaluate(cases,SCORES,title)


if __name__=="__main__":
    d,sd=predictions()
    swap(d)
    agreement(d,GROUP+["nominal_mode"],"tier","Same instruction, coach-rated mode differed")
    agreement(sd,["singer"],"thick","Different songs, human thickness")
