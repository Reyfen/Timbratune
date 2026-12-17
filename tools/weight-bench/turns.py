"""Test the effect of a mid-attempt reversal without rendering or playing sound."""
import numpy as np
import pandas as pd
from vowels import learn,transform,compare
from vowel_data import rows


def segment_score(x,y):
    if min(len(x),len(y))<8:
        return np.nan
    return compare(x,y)[-1]


def rolling():
    # Build short clips from independent 2 s excerpts. One speaker, no repeated
    # recording within a trial. The order and signs are counterbalanced.
    cropped=rows("cropped")
    data=transform({k:z for k,z in cropped.items() if k.endswith("_2")},learn())
    records=[]
    for speaker in range(49,108):
        for i in range(6):
            def chunk(offset,tilt):
                task=16+(i+offset)%6
                return data[f"ears_p{speaker:03d}_sentences_{task}_regular_{tilt}_2"]
            # Use two bursts from a separate practice take for comparison.
            reference=np.vstack([chunk(0,0),chunk(1,0)])
            for before,after in [(0,0),(8,8),(-8,-8),(8,-8),(-8,8),(8,0),(-8,0)]:
                x,y=chunk(2,before),chunk(3,after)
                if min(len(x),len(y),len(reference))<8:
                    continue
                records.append(dict(person=speaker,before=before,after=after,
                                    first=segment_score(x,reference),
                                    recent=segment_score(y,reference),
                                    whole=segment_score(np.vstack([x,y]),reference)))
    return pd.DataFrame(records)


def test(d):
    dev=d[(d.person<=70)&(d.before==0)&(d.after==0)]
    held=d[d.person>70].copy()
    print("Clips scored",len(held),"of",37*6*7)
    recent=dev.recent.abs().quantile(.90)
    whole=dev.whole.abs().quantile(.90)
    print("Gate (short, full)",round(recent,2),round(whole,2))
    def vote(score,threshold):
        return np.where(abs(score)>threshold,np.sign(score),0)
    held["trailing"]=vote(held.whole,whole)
    held["latest"]=vote(held.recent,recent)
    # Refuse to carry a stale direction when the newer sample contradicts
    # the long estimate. A decisive new sample can stand on its own.
    held["adaptive"]=np.where(held.latest!=0,held.latest,
                              np.where(held.recent*held.whole>0,held.trailing,0))
    held["guarded"]=np.where(held.whole*held.recent>0,held.trailing,0)
    for name,group in [("no added filter",held[(held.before==0)&(held.after==0)]),
                       ("consistent change",held[(held.before!=0)&(held.after==held.before)]),
                       ("reversal",held[held.before*held.after<0]),
                       ("return to baseline",held[(held.before!=0)&(held.after==0)])]:
        print(name,len(group))
        for method in ["trailing","latest","adaptive","guarded"]:
            val=group[method]
            print(method,"correct direction",round((val*group.after>0).mean(),3),
                  "wrong or stale",round(((val*group.after<0)|((group.after==0)&(val!=0))).mean(),3),
                  "no alert",round((val==0).mean(),3))


if __name__=="__main__":
    test(rolling())
