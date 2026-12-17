"""Fit only on simulated changes. Evaluate large and opposing shifts on new sentences."""
import numpy as np
import pandas as pd
from guard import train_guard,apply_guard
from vowels import learn, transform
from vowel_data import rows
from combine import ALL, cue, fit, add
from compare_attempts import RECENT


def pairs(raw,model,corrected):
    z=transform(raw,model)
    results=[]
    for key,a in z.items():
        person,idx,st,size,tilt=map(int,key.split("_"))
        if idx!=2:
            continue
        refs=[f"{person}_{j}_0_0_0" for j in [0,1]]
        def reference(data):
            return np.concatenate([data[k] for k in refs])
        b=reference(z)
        if min(len(a),len(b))<8:
            continue
        ar,br=raw[key],reference(raw)
        delta=12*(np.median(ar[:,-1])-np.median(br[:,-1]))
        aug=np.median(corrected[key])-np.median(reference(corrected))
        results.append((person,st,size,tilt,delta,aug,*cue(a,b,ar,br)))
    return pd.DataFrame(results,columns=["person","st","scale","tilt","observed","aug"]+ALL)


def rates(df,names,gate):
    stable=df[df.tilt==0][names]
    changed=df[df.tilt!=0]
    aligned=changed[names].mul(np.sign(changed.tilt),axis=0)
    print("available",len(stable),len(aligned))
    print(pd.DataFrame(dict(gate=gate,drift=stable.abs().median(),response=aligned.median(),
          alert=(stable.abs()>gate).mean(),correct=(aligned>gate).mean(),wrong=(aligned< -gate).mean())).round(3))


def main():
    raw=rows("jumps")
    model=learn()
    linear=model[0]["linear"]
    df=pairs(raw,model,apply_guard(raw,linear,train_guard(raw,linear)))
    train=df[df.person<=48].assign(same=True)
    weights=fit(train)
    df=add(df,weights)
    df["current"]=df.matched
    names=["current","matched","plus","aug"]
    dev=df[(df.person>48)&(df.person<=70)&(df.tilt==0)]
    gate=dev[names].abs().quantile(.90)
    gate["current"]=RECENT
    held=df[df.person>70].copy()
    print("Test",len(held),"of",37*27,"speech comparisons")
    print("Median observed pitch difference by imposed semitones")
    print(held.groupby("st")["observed"].median().round(2))
    print("current = matched at ordinary-speech gate. Others use jump dev gates.")
    rates(held,names,gate)
    for tag,g in held.groupby(np.where(held.st==0,np.where(held.scale==0,"neither","size"),
                                  np.where(held.scale==0,"pitch",np.where(held.scale*held.st<0,"opposed","together")))):
        print(tag)
        rates(g,names,gate)
    print("Same utterance with other controls fixed. Median absolute movement from center")
    for axis,other in [("st","scale"),("scale","st")]:
        ref=held[held[axis]==0].set_index(["person",other,"tilt"])[names]
        pos=held[held[axis]!=0].set_index(["person",other,"tilt"])[names]
        print(axis,(pos-ref).abs().median().round(2).to_dict())


if __name__=="__main__":
    main()
