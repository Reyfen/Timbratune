"""Negative control. Predict the apparent change from song identity alone."""
from itertools import combinations
import numpy as np
import pandas as pd
from songs import labels,corpus
from same_voice import evaluate
from vowels import learn,transform,compare
from vowel_data import rows


def data():
    d=labels().merge(corpus(),on="rec_id",validate="one_to_one")
    raw=rows("songs")
    spec=transform(raw,learn())
    pairs=[]
    for person,g in d.groupby("singer"):
        for a,b in combinations(g.sort_values("song").itertuples(),2):
            def thin(k):
                return spec[k][np.linspace(0,len(spec[k])-1,180).astype(int)]
            score=compare(thin(a.rec_id),thin(b.rec_id))[-1]
            h12=np.median(raw[b.rec_id][:,14])-np.median(raw[a.rec_id][:,14])
            pairs.append((person,a.song,b.song,a.thick-b.thick,a.legacy-b.legacy,
                          h12,score,12*np.log2(b.app_hz/a.app_hz)))
    return pd.DataFrame(pairs,columns=["who","song1","song2","gap","legacy","less_h12","matched","lower"])


def test(d):
    # All fifteen song pairs per singer. Exclude the current singer from each mean,
    # including pairs with tied human scores in the other singers' reference.
    cols=["gap","legacy","less_h12","matched","lower"]
    ref=d.groupby(["song1","song2"])[cols]
    other=(ref.transform("sum")-d[cols])/(ref.transform("size").to_numpy()[:,None]-1)
    d["song_id"]=other.gap
    d["song_id"]=d.song_id.mask(d.song_id.abs()<1e-6,0)
    print("Leave-one-singer-out, mean rating gap of the other 21 singers for these songs")
    ok=d.gap.abs()>1e-6
    evaluate(d[ok],["song_id","legacy","less_h12","matched","lower"],"Original differences")
    print("MAE all pairs, no change",round(d.gap.abs().mean(),3),"song only",round((d.gap-other.gap).abs().mean(),3))
    residual=d.copy()
    residual[cols]-=other
    evaluate(residual[residual.gap.abs()>1e-6],cols[1:],"Within-person deviation beyond usual song difference")
    print("Standard deviation of gaps",d[cols].std().round(3).to_dict())
    print("After removing song means",residual[cols].std().round(3).to_dict())


if __name__=="__main__":
    test(data())
