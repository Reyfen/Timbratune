"""Calibrate a second-check requirement from unfiltered development comparisons."""
import numpy as np
import pandas as pd
from vowel_data import rows
from vowels import linear_fit,PROJ
from guard import train_guard,apply_guard
from compare_attempts import matched, RECENT
from overlap import mismatch


def cases(raw,linear,reg,kind):
    corrected=apply_guard(raw,linear,reg)
    data={k:np.column_stack([x[:,1:14]@linear,x[:,1:14]@PROJ,x[:,-1]]) for k,x in raw.items()}
    for key in raw:
        if kind=="jump":
            person,idx,st,size,tilt=map(int,key.split("_"))
            if person<=48 or idx!=2:
                continue
            refs=[f"{person}_{j}_0_0_0" for j in [0,1]]
        elif kind=="phrases":
            _,sp,_,idx,_,tilt,_=key.split("_")
            tilt=int(tilt)
            person=int(sp[1:])
            refs=[f"ears_{sp}_sentences_{16+(int(idx)-16+j)%6}_regular_0_2" for j in [-3,-2]]
        else:
            sp,case,mic,_,tilt=key.split("_")
            person=int(sp)
            tilt=int(tilt)
            if case!="different" or abs(tilt) not in [0,8] or (mic=="ref")!=(kind=="broken"):
                continue
            refs=[f"{person}_start_ref_0_0"]
        def stack(d):
            return np.concatenate([d[k] for k in refs])
        a,b=data[key],stack(data)
        if min(len(a),len(b))<8:
            continue
        estimate=matched(a,b)
        guard=np.median(corrected[key])-np.median(stack(corrected))
        u,v=a.copy(),b.copy()
        u[:,0],v[:,0]=corrected[key],stack(corrected)
        local=matched(u,v)
        pitch=12*(np.median(a[:,-1])-np.median(b[:,-1]))
        yield (kind,person,tilt,estimate,guard,pitch,local,*mismatch(a[:,1:14],b[:,1:14]))


def test():
    linear=linear_fit()[0]
    raw=rows("jumps")
    reg=train_guard(raw,linear)
    examples=list(cases(raw,linear,reg,"jump"))
    clips={k:x for k,x in rows("cropped").items() if k.endswith("_2")}
    examples.extend(cases(clips,linear,reg,"phrases"))
    stress=rows("stress_test")
    for group in ["broken","mic"]:
        examples.extend(cases(stress,linear,reg,group))
    df=pd.DataFrame(examples,columns=["kind","person","tilt","estimate","guard","pitch","local","full","mid","absolute"])
    df["support"]=df.guard*np.sign(df.estimate)
    df["paired"]=df.local*np.sign(df.estimate)
    df["band"]=np.where(df.pitch.abs()<=3,"near","far")
    # Second opinion only matters when the original would issue an alert.
    dev=df[(df.person<=70)&(df.tilt==0)]
    gate=dev.support.where(dev.estimate.abs()>RECENT,0).groupby(dev.kind).quantile(.90)
    print("Support required for 10% alert on unfiltered development phrases")
    print(gate.round(3))
    threshold=gate.loc[["jump","phrases"]].max()
    calibrate=dev[dev.kind.isin(["jump","phrases"])]
    limits=calibrate.paired.where(calibrate.estimate.abs()>RECENT,0).groupby([calibrate.kind,calibrate.band]).quantile(.90).groupby(level=1).max()
    print("Paired limits by pitch band",limits.to_dict())
    hold=df[df.person>70].copy()
    print("Held out. Baseline, both required, guard only at its own threshold")
    hold["original"]=np.where(hold.estimate.abs()>RECENT,np.sign(hold.estimate),0)
    hold["both"]=np.where(hold.support>threshold,hold.original,0)
    hold["second"]=np.where(hold.guard.abs()>7.519,np.sign(hold.guard),0)
    hold["paired_vote"]=np.where(hold.paired>hold.band.map(limits),hold.original,0)
    for kind,g in hold.groupby("kind"):
        same=g[g.tilt==0]
        changed=g[g.tilt!=0]
        print(kind,len(same),len(changed))
        cols=["original","both","second","paired_vote"]
        aligned=changed[cols].mul(np.sign(changed.tilt),axis=0)
        print(pd.DataFrame(dict(alert=(same[cols]!=0).mean(),correct=(aligned>0).mean(),
              wrong=(aligned<0).mean(),silent=(aligned==0).mean())).round(3))


if __name__=="__main__":
    test()
