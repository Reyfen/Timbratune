"""Cross-text trial. Separate a spectral-tilt change from differences between phrases."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import soundfile as sf
from acoustic import DATA, OUT, FS, BANDS, inventory, features, resample
from trials import table, apply, pairs, modes, microphone
from virtual_mics import get_weights
from perception import listeners, partial


def excerpts(job):
    person,task,path=job
    x,fs=sf.read(DATA/path)
    x=resample(x,fs)
    # Different test mechanism from WORLD. Roll a high shelf into actual speech.
    f=np.fft.rfftfreq(len(x),1/FS)
    spectrum=np.fft.rfft(x)
    rows=[]
    for tilt in (0,-8,8):
        if person<=48 and tilt:
            continue
        y=np.fft.irfft(spectrum*10**(tilt/20*(1-np.exp(-(f/2050)**3))),len(x))
        for duration in [2,4,8]:
            rows.append(dict(person=person,task=task,tilt=tilt,seconds=duration,
                             **features(y[:FS*duration],FS)))
    return rows


def corpus():
    path=OUT/"phrases.csv"
    if not path.exists():
        r=inventory()
        r=r[(r.source=="ears") & (r["style"]=="regular") &
            r.text_id.isin(["rainbow_03","rainbow_04","rainbow_05","rainbow_06","sentences_01","sentences_15"])]
        jobs=[(int(x.speaker_uid[-3:]), x.text_id,x.audio_path) for x in r.itertuples()]
        with ProcessPoolExecutor(7) as ex:
            df=pd.DataFrame([row for batch in ex.map(excerpts,jobs) for row in batch])
        df.to_csv(path,index=False)
    return pd.read_csv(path)


def fit_phrase(d, phrase, v):
    d=d[(d.person<=48)].dropna(subset=BANDS)
    phrase=phrase[(phrase.person<=48)&(phrase.tilt==0)].dropna(subset=BANDS)
    # Same voice in regular speech varies naturally. Use this as a soft penalty only.
    x=(d[BANDS]-d.groupby("person")[BANDS].transform("mean")).to_numpy()
    y=-d.tilt.to_numpy()
    z=(phrase[BANDS]-phrase.groupby(["person","seconds"])[BANDS].transform("mean")).to_numpy()
    m=microphone(v[v.singer<=2],BANDS).to_numpy()
    p=np.eye(x.shape[1])-1/x.shape[1]
    result={}
    for name,q,k in [("words",3,0),("mix",3,.2),("strict",10,1)]:
        cov=x.T@x/len(x)+q*z.T@z/len(z)+k*m.T@m/len(m)
        b=p@np.linalg.solve(p@cov@p+2*np.eye(len(p)),p@(x.T@y/len(x)))
        result[name]=pd.Series(b,index=BANDS)
    return result


def compare(d,names):
    clean=d[d.tilt==0].set_index(["person","task","seconds"])[names]
    # Each excerpt is compared with a different recording by the same person.
    tasks=sorted(d.task.unique())
    other={x:tasks[(i+1)%len(tasks)] for i,x in enumerate(tasks)}
    diff=d[names].copy()
    baseline=d[["person","task","seconds"]].copy()
    baseline.task=baseline.task.map(other)
    diff=clean.reindex(pd.MultiIndex.from_frame(baseline)).set_axis(d.index)-diff
    return diff


if __name__=="__main__":
    d=corpus()
    v=modes(inventory())
    w={**get_weights(),**fit_phrase(table("swings"),d,v)}
    names=list(w)
    d=apply(d,w)
    a=compare(d,names)
    # Lock gates to the upper 90th percentile on development speakers only.
    print("Scores",names)
    for seconds in (2,4,8):
        dev=(d.person.between(49,70))&(d.seconds==seconds)&(d.tilt==0)
        threshold=a[dev].abs().quantile(.90)
        hold=(d.person>70)&(d.seconds==seconds)
        stable=a[hold&(d.tilt==0)].dropna()
        changed=a[hold&(d.tilt!=0)].dropna()
        sign=changed.mul(np.sign(d.loc[changed.index,"tilt"]),axis=0)
        print(seconds,"s valid",len(stable),len(changed),"of",hold.sum(),"gate",threshold.round(2).to_list())
        print("  no added shelf, median drift",stable.abs().median().round(2).to_list())
        print("  no added shelf, alert",(stable.abs()>threshold).mean().round(3).to_list())
        print("  8 dB, correct alert",(sign>threshold).mean().round(3).to_list())
        print("  8 dB, wrong alert",(sign< -threshold).mean().round(3).to_list())
    real=apply(v[v.singer==4].dropna(subset=BANDS),w)
    print("S4 neutral > full", (pairs(real,names)>0).mean().round(3).to_list())
    l=apply(listeners(),w)
    print("130 speech ratings, partial rank correlation controlling measured pitch")
    print([round(partial(l[c],l["thick-thin"],l[["app_hz"]]),3) for c in names])
    controls=apply(table("rainbow"),w).set_index("rec_id")[names]
    for variant in ["bass","rolloff","clip","puff","burst","h1","oq70","tilt"]:
        delta=np.array([controls.loc[k]-controls.loc[k.split(".")[0]+(".oq45" if variant=="oq70" else ".clean")]
                        for k in controls.index if k.endswith("."+variant)])
        print(variant,np.median(abs(delta),axis=0).round(2),abs(delta).max(axis=0).round(2))
