"""Check contact cues across speakers, signal quality, pitch and channel conditions."""
import numpy as np
from scipy.stats import spearmanr
from scipy import signal
from contact_test import dataset, fit, COLUMNS
from voice_frames import analyze
from acoustic import FS
from virtual_mics import MICS,filtered


def correlation(x,y):
    return round(spearmanr(x,y).statistic,3) if len(x)>=50 else np.nan


def check():
    df=dataset()
    d=df[df.speaker.str[-2:].astype(int)>6].copy()
    model=fit(df)
    model.n_jobs=1
    d["prediction"]=model.predict(d[COLUMNS].to_numpy())
    d["hz"]=200*2**d.log_pitch
    print("Within-speaker contact association and reference conditions")
    print("speaker  Hz  span  retained   all  strict  145-185Hz   50%threshold")
    for who,x in d.groupby("speaker"):
        strict=x[(x.span>x.span.median())&(x.jump<.08)&(x.periodic>.85)]
        overlap=x[x.hz.between(145,185)]
        print(who,round(x.hz.median()),round(x.span.median(),3),len(strict),
              correlation(x.prediction,x.c35),correlation(strict.prediction,strict.c35),
              correlation(overlap.prediction,overlap.c35),correlation(x.prediction,x.c50))
    return model


def pulses(hz,oq,close,vowel):
    # Toy flow pulse, defined nonzero portion of the period [0,oq).
    t=np.arange(FS)/FS
    phase=(t*hz+.035*np.sin(2*np.pi*4*t))%1
    rise=oq-close
    x=np.where(phase<rise, .5-.5*np.cos(np.pi*phase/rise),
               np.where(phase<oq,np.cos(.5*np.pi*(phase-rise)/close),0))
    x=np.diff(x,prepend=0)
    for f,bw in zip((*vowel,4100,5000),[65,90,120,190,230]):
        r=np.exp(-np.pi*bw/FS)
        x=signal.lfilter([1],[1,-2*r*np.cos(2*np.pi*f/FS),r*r],x)
    return x*signal.windows.tukey(len(x),.1)/np.max(abs(x))


def synthetic(model):
    examples={}
    for hz in [95,150,210,270,340,420]:
        for vowel in [(330,2180,2890),(475,1650,2550),(770,1250,2770),(350,920,2380)]:
            for close in [.11,.24]:
                for oq in [.42,.59,.76]:
                    x=pulses(hz,oq,close,vowel)
                    for mic in ["ref","thin","bass"]:
                        _,z=analyze(filtered(x,MICS[mic]),FS)
                        if len(z)>=8:
                            examples[hz,vowel,close,oq,mic]=np.median(z,axis=0)
    print("Open fraction, closure duration, vowel, pitch and mic grid",len(examples),"of 432")
    rows=list(examples.values())
    pred=model.predict(np.array(rows))
    import pandas as pd
    result=pd.DataFrame(list(examples.keys()),columns=["hz","vowel","close","oq","mic"])
    result["h12"]=-np.array(rows)[:,13]
    result["pred"]=pred
    result["measured"]=200*2**np.array(rows)[:,-1]
    result["tracked"]=abs(np.log2(result.measured/result.hz))<.08
    print("Pitch within .96 st",result.tracked.sum())
    for cue in ["h12","pred"]:
        keys=["hz","vowel","close","mic"]
        grid=result.pivot(index=keys,columns="oq",values=cue)
        diff=(grid[.42]-grid[.76]).dropna()
        print(cue,"correct ordering low vs high open fraction",len(diff),(diff>0).mean().round(3))
        print("by Hz",(diff>0).groupby("hz").mean().round(2).to_dict())
        for var in ["oq","vowel","mic","close","hz"]:
            groups=result.groupby([k for k in keys+["oq"] if k!=var])[cue]
            spread=(groups.max()-groups.min())[groups.count()==result[var].nunique()]
            print(var,"median range",round(spread.median(),4))


if __name__=="__main__":
    synthetic(check())
