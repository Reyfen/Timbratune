"""Cross-language controls on verified Japanese phonations. No presumed weight labels."""
from itertools import combinations
import numpy as np
import pandas as pd
from acoustic import OUT
from external import toyama
from voice_frames import analyze
from vowel_data import rows
from vowels import learn,transform,compare
from guard import train_guard,apply_guard
from compare_attempts import decide
from trials import table


def load():
    dest=OUT/"vf_toyama.npz"
    if not dest.exists():
        data={}
        for meta,x in toyama():
            t,z=analyze(x,44100)
            data[meta["rec_id"]]=np.column_stack([t,z]).astype("f")
        np.savez(dest,**data)
    return rows("toyama")


def main():
    raw=load()
    model=learn()
    w=model[0]["linear"]
    z=transform(raw,model)
    aux=apply_guard(raw,w,train_guard(rows("jumps"),w))
    d=table("toyama").set_index("rec_id")
    print("Available",sum(len(v)>=8 for v in z.values()),"of",len(d))
    def summarize(title,pairs):
        records=[]
        for a,b,who in pairs:
            if min(len(z[a]),len(z[b]))<8:
                continue
            wide,_,_,shape,match=compare(z[a],z[b])
            h12=np.median(raw[b][:,14])-np.median(raw[a][:,14])
            adjust=np.median(aux[a])-np.median(aux[b])
            records.append((who,d.at[a,"legacy"]-d.at[b,"legacy"],h12,wide,shape,match,adjust))
        v=pd.DataFrame(records,columns=["who","legacy","less_h12","wide","shape","matched","adjusted"])
        print(title,"usable",len(v),"of",len(pairs),"speakers",v.who.nunique())
        x=v.drop(columns="who")
        print("median absolute",x.abs().median().round(2).to_dict())
        print("median signed",x.median().round(2).to_dict())
        states=[decide(r.matched,r.matched,r.adjusted) for r in v.itertuples()]
        print("both estimates",sum("increase" in s for s in states),"up",sum("decrease" in s for s in states),"down")
    vowels=d[d.task.isin(list("aiueo"))]
    pairs=[]
    for (who,_,_),g in vowels.groupby(["speaker","level","quality"]):
        pairs.extend((a,b,who) for a,b in combinations(g.index,2))
    summarize("Changed vowel only, same level and verified category",pairs)
    pairs=[]
    for (who,_,_),g in vowels.groupby(["speaker","task","quality"]):
        keys=dict(zip(g.level,g.index))
        if "_loud" in keys and "_soft" in keys:
            pairs.append((keys["_loud"],keys["_soft"],who))
    summarize("Loud minus soft, same vowel and verified category",pairs)
    for quality in ["BreathyV","TenseV"]:
        for name,subset in [("single vowel",vowels),("multiple sounds",d[~d.index.isin(vowels.index)])]:
            pairs=[]
            for (who,_,_),g in subset.groupby(["speaker","task","level"]):
                keys=dict(zip(g.quality,g.index))
                if quality in keys and "ModalV" in keys:
                    pairs.append((keys[quality],keys["ModalV"],who))
            summarize(name+" "+quality+" minus modal",pairs)


if __name__=="__main__":
    main()
