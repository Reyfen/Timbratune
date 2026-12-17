"""Does apparent confidence predict agreement with whole-song ratings on four-second clips?"""
import numpy as np
import pandas as pd
from accuracy import HERE, design, bootstrap
from confidence import GROUPS
from hybrid_eval import calibration, folds
from short_test import collect


def evaluate(d,c,level):
    q=collect(d,c,level)
    q=q[q.gap.abs()>1.e-6].copy()
    q["half"]=(q.scaled+q.hybrid)*.5
    output=[]
    for field in ["release","hybrid","half"]:
        assert (q[field]!=0).all()
        counts=q.groupby("pair").gap.transform("size")
        same=q.groupby(["pair",q[field]>0]).gap.transform("size")-1
        band=np.minimum(4,5*same//(counts-1))
        estimate=q["scaled" if field=="release" else field]
        limit=estimate.abs().quantile(.8)
        choose=[(label,band==i) for i,label in enumerate(GROUPS)]
        choose.extend([("unanimous",same==counts-1),("top fifth by size",estimate.abs()>=limit),
                       ("release and hybrid agree",q.release*q.hybrid>0)])
        for label,mask in choose:
            sub=q.loc[mask]
            if sub.empty:
                continue
            r=bootstrap(sub,[field])[0]
            error=abs(estimate[mask]-sub.gap)
            output.append(dict(level=level,method=field,subset=label,sections=len(sub),pairs=sub.pair.nunique(),
                          singers=r["singers"],correct=r["correct"],pct=r["pct"],low=r["low"],high=r["high"],
                          mae=error.mean(),p90=error.quantile(.9),zero_mae=sub.gap.abs().mean()))
        assert sum(r["sections"] for r in output if r["method"]==field and r["subset"] in GROUPS)==len(q)
    return output


if __name__=="__main__":
    d=design()
    c=calibration(d,list(folds(d)))
    frame=pd.DataFrame([r for level in ["clean","medium"] for r in evaluate(d,c,level)])
    print(frame.round(2).to_string(index=False))
    frame.to_csv(HERE/"short-confidence.csv",index=False,float_format="%.5f")
