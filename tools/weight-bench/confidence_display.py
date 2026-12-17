"""Compact aggregate counts for the four interactive confidence panels."""
import json
import numpy as np
import pandas as pd
from confidence import HERE, METHODS, CASES, load, targets
from acoustic import OUT


def panels():
    d=load()
    methods=list(METHODS)
    if (OUT/"private_hybrid.csv").exists():
        hybrid=pd.read_csv(OUT/"private_hybrid.csv")
        for key in ["a","b","mic","section"]:
            assert hybrid[key].equals(d[key])
        d=d.join(hybrid.filter(regex="^hybrid"))
        methods.append("hybrid")
    data={}
    choices={"all":np.ones(len(d),bool),"files":np.ones(len(d),bool),
             "alert":d.previous_vote!=0,"silent":d.previous_vote==0}
    choices.update({mic:d.mic==mic for mic in d.mic.unique()})
    choices.update({str(i):d.section==i for i in range(8)})
    choices["headset_example"]=(d.a=="owner_extrahigh_small_light") & (d.b=="owner_low_small_heavy") & (d.mic=="headset")
    for mode in CASES:
        compare=targets(d,mode)
        for method in methods:
            x=d[method].to_numpy()
            y=d[method+"_"+mode if mode in ["mild","medium","strong"] else method].to_numpy()[compare]
            assert np.isfinite(y).all()
            confidence=100*(x[:,None]*y>0).mean(axis=1)
            err=abs(x[:,None]-y)
            for tag,mask in choices.items():
                q=confidence[mask]
                if tag=="files":
                    q=np.array([confidence[((d.a==take)|(d.b==take))&(d.mic==mic)].mean()
                                for take in sorted(set(d.a)|set(d.b)) for mic in d.mic.unique()])
                bins=np.histogram(q,[0,20,40,60,80,100])[0]
                assert bins.sum()==len(q)
                numbers=[round(float(n),2) for n in [q.mean(),np.median(q),np.percentile(err[mask],95)]]
                data.setdefault(tag,{})[method+"_"+mode]=bins.tolist()+numbers
    return data


if __name__=="__main__":
    print(json.dumps(panels(),separators=(",",":")))
