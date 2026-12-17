"""Check song confounding, magnitude bins, and pitch direction as possible shortcuts."""
import numpy as np
import pandas as pd
from accuracy import bootstrap, design, HERE
from hybrid_eval import calibration, folds, residual_model
from hybrid import augment, load_repr


def center(d,x):
    # Subtract the OTHER 21 singers' mean for the same song pair.
    s=pd.Series(x,index=d.index)
    total=s.groupby([d.song1,d.song2]).transform("sum")
    return s-(total-s)/21


def main():
    d=design()
    c=calibration(d,list(folds(d)))
    assert c.index.equals(d.index)
    w=residual_model()
    rows=[]
    for level in ["clean","medium"]:
        b,_=augment(d,level)
        f=d.copy()
        f["release"]=b["release"]
        f["hybrid"]=.5*(c.adaptive*b["switch"]+c.residual*b["residual"])
        ref=pd.read_csv(HERE/f"hybrid-{level}.csv").set_index("method").loc["hybrid"]
        assert np.isclose(abs(f.hybrid-f.gap).mean(),ref.mae)
        values={k:v[:192]@w for k,v in load_repr(level).items()}
        assert np.allclose(f.a.map(values)-f.b.map(values),b["residual"])
        # Compare the same vocalist against the typical song-to-song change.
        # This control uses the held-out songs only for diagnosis, never training.
        f["song_prior"]=f.gap-center(d,f.gap)
        f.loc[f.song_prior.abs()<1.e-6,"song_prior"]=0
        f["lower_pitch"]=-d.st
        f["acoustic"]=b["switch"]
        f["speech_residual"]=b["residual"]
        cols=["release","hybrid","acoustic","speech_residual","lower_pitch","song_prior"]
        centered=f.copy()
        for k in ["gap",*cols[:-1]]:
            centered[k]=center(d,f[k])
        rankable=f.gap.abs()>1.e-6
        g=f[rankable]
        groups=[("all",g,cols),("centered",centered[centered.gap.abs()>1.e-6],cols[:-1]),
                ("unusual direction",g[g.gap*g.song_prior<0],cols),
                ("similar pitch",g[g.st.abs()<=1],cols),("different pitch",g[g.st.abs()>1],cols)]
        for lo,hi in [(0,.05),(.05,.1),(.1,.2),(.2,np.inf)]:
            groups.append((f"predicted {lo}-{hi}",g[(g.hybrid.abs()>=lo)&(g.hybrid.abs()<hi)],cols[:2]))
        for tag,sub,methods in groups:
            for row in bootstrap(sub,methods):
                rows.append(dict(level=level,subset=tag,**row))
    report=pd.DataFrame(rows)
    print(report[["level","subset","method","n","pct","low","high"]].round(1).to_string(index=False))
    report.to_csv(HERE/"song-control.csv",index=False,float_format="%.5f")


if __name__=="__main__":
    main()
