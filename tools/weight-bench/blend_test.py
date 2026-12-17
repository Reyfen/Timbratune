"""What fraction of the older score can we retain without losing the listener gains?"""
import numpy as np
import pandas as pd
from acoustic import OUT
from accuracy import HERE, design
from confidence import targets
from hybrid import augment
from hybrid_eval import calibration, folds
from short_test import collect


def experiment():
    d=design()
    c=calibration(d,list(folds(d)))
    assert c.index.equals(d.index)
    private=pd.read_csv(OUT/"private_hybrid.csv")
    slope=calibration(d,[(0,np.arange(len(d)))]).legacy.iloc[0]
    rows=[]
    for level in ["clean","medium"]:
        base=augment(d,level)[0]
        old=base["release"]*c.legacy
        other=.5*(base["switch"]*c.adaptive+base["residual"]*c.residual)
        windows=collect(d,c,level)
        for share in [0,.1,.25,.5,.75,.9,1]:
            def combine(x,y):
                return share*x+(1-share)*y
            guess=combine(old,other)
            rank=base["release"] if share==1 else guess
            short=combine(windows.scaled,windows.hybrid)
            def pct(v,gap):
                ok=gap.abs()>1.e-6
                signs=np.sign(v*gap)
                return 50*(1+signs[ok].mean())
            row=dict(level=level,old_share=share,accuracy=pct(rank,d.gap),mae=abs(guess-d.gap).mean(),
                     big=pct(rank,d.gap.where(d.gap.abs()>=1)),
                     short_pct=pct(windows.release if share==1 else short,windows.gap),
                     short_mae=abs(short-windows.gap).mean())
            def inputs(suffix):
                return combine(private["release"+suffix]*slope,private["hybrid"+suffix]).to_numpy()
            x=inputs("")
            for case in ["fixed","other","mic_only","medium"]:
                t=targets(private,case)
                y=inputs("_medium" if case=="medium" else "")[t]
                row["repeat_"+case]=100*(x[:,None]*y>0).mean()
            rows.append(row)
    result=pd.DataFrame(rows)
    print(result.round(3).to_string(index=False))
    result.to_csv(HERE/"blend-test.csv",index=False,float_format="%.6f")


if __name__=="__main__":
    experiment()
