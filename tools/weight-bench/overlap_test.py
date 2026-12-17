"""Compare refusal rules on seen-language development and independent speech."""
from itertools import combinations
import numpy as np
import pandas as pd
from trials import table
from vowel_data import rows
from vowels import linear_fit,PROJ
from guard import train_guard,apply_guard
from compare_attempts import matched,RECENT,SUPPORT
from overlap import mismatch,comparable,RELATIVE_LIMIT,ABSOLUTE_LIMIT
from gate_test import cases


def singles(raw,linear,reg):
    d=table("toyama")
    d=d[d.task.isin(list("aiueo"))]
    adj=apply_guard(raw,linear,reg)
    data={k:np.column_stack([x[:,1:14]@linear,x[:,1:14]@PROJ]) for k,x in raw.items()}
    for cols,kind in [(["speaker","level","quality"],"other_vowel"),
                      (["speaker","level","task"],"same_vowel")]:
        for _,q in d.groupby(cols):
            for i,j in combinations(q.rec_id,2):
                a,b=data[i],data[j]
                if min(len(a),len(b))<8:
                    continue
                who=q.speaker.iloc[0]
                subset=1000 if int(who[1:])<=(3 if who[0]=="f" else 5) else 2000
                yield (kind,subset,0,matched(a,b),np.median(adj[i])-np.median(adj[j]),
                       0.,0.,*mismatch(a[:,1:],b[:,1:]))


def test():
    linear=linear_fit()[0]
    raw=rows("jumps")
    reg=train_guard(raw,linear)
    examples=list(cases(raw,linear,reg,"jump"))
    examples.extend(cases({k:x for k,x in rows("cropped").items() if k.endswith("_2")},linear,reg,"phrases"))
    examples.extend(cases(rows("stress_test"),linear,reg,"broken"))
    examples.extend(singles(rows("toyama"),linear,reg))
    df=pd.DataFrame(examples,columns=["kind","person","tilt","estimate","guard","pitch","local","full","mid","absolute"])
    dev=df[(df.person<=70)&(df.tilt==0)]
    hold=df[df.person>70].copy()
    print("Mismatch in development data, 95th percentile")
    limits=dev.groupby("kind")[["full","mid"]].quantile(.95)
    print(limits.round(3))
    hold["original"]=(hold.estimate.abs()>RECENT)&(hold.guard*np.sign(hold.estimate)>SUPPORT)
    for name in ["full","mid"]:
        for scope in ["phrases","joint"]:
            gate=limits.loc["phrases",name] if scope=="phrases" else limits.loc[["phrases","jump"],name].max()
            hold[name+"_"+scope]=hold[name]<=gate
    cols=["full_phrases","mid_phrases","full_joint","mid_joint"]
    # For single vowels with little within-clip variation the relative distance
    # can be large despite a very small absolute separation.
    q=hold[(hold.person==1000)&(hold.kind=="other_vowel")].absolute.quantile(.05)
    print("Absolute rescue cutoff, 5th percentile of different vowels in eight speakers",q)
    assert abs(q-ABSOLUTE_LIMIT)<.001 and abs(limits.loc["jump","mid"]-RELATIVE_LIMIT)<.001
    hold["rescue"]=comparable(hold.mid,hold.absolute)
    cols.append("rescue")
    for kind,g in hold.groupby("kind"):
        print(kind,len(g),"accepted",g[cols].mean().round(3).to_dict())
        for shifted,x in g.groupby(g.tilt!=0):
            alert=x[cols].mul(x.original,axis=0)
            print("shifted" if shifted else "no added shelf",len(x),"before",int(x.original.sum()),
                  "after",alert.sum().to_dict())


    print("Separate eight-speaker Japanese test")
    for kind,g in hold[hold.person==2000].groupby("kind"):
        print(kind,len(g),"before",int(g.original.sum()),"accepted",g[cols].mean().round(3).to_dict(),
              "alerts",g[cols].mul(g.original,axis=0).sum().to_dict())


if __name__=="__main__":
    test()
