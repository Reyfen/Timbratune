"""Practice stress test. Same speaker, different phrases, unsteady pitch and interrupted audio."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import pyworld
import soundfile as sf
from scipy import signal

from acoustic import FS, OUT, DATA, inventory, reading, features, resample
from virtual_mics import MICS, playback, filtered, get_weights
from mic_check import measure_probe, correction, score

SHIFTS = [-14,-8,-4,0,4,8,14]


def envelope(path):
    x,fs = sf.read(DATA/path)
    x = resample(x,fs)[:FS*4]
    f0,t = pyworld.dio(x, FS, f0_floor=70, f0_ceil=500)
    f0 = pyworld.stonemask(x,f0,t,FS)
    spec = pyworld.cheaptrick(x,f0,t,FS,f0_floor=70)
    ap = pyworld.d4c(x,f0,t,FS,fft_size=2*(spec.shape[1]-1))
    return f0,t,spec,ap


def render(job,extract=None):
    if extract is None:
        extract=lambda x: features(x,FS)
    person, path1, path2 = job
    rng = np.random.default_rng(person)
    rows=[]
    f,t,s,a = envelope(path1)
    y = pyworld.synthesize(f,s,a,FS)
    rows.append(dict(person=person,case="start",mic="ref",delta=0,**extract(y)))
    for case, path in [("repeat",path1),("different",path2)]:
        f,t,s,a = envelope(path)
        freq=np.linspace(0,FS/2,s.shape[1])
        for direction in [-1,1]:
            # Short broken attempts, pitch wobble, overshoot then reversal.
            target = 345 if direction>0 else 95
            multiplier = target/np.median(f[f>0])
            wobble = 3*np.sin(2*np.pi*2.7*t)+np.where(t<1.6,3,-2)*direction
            pitch=np.where(f>0,np.clip(f*multiplier*2**(wobble/12),70,485),0)
            factor = 1.21 if direction>0 else .82
            warped = np.array([np.interp(freq/factor,freq,row) for row in s])
            # Different tilt profile from training, with a randomized transition.
            shelf = 1/(1+(rng.uniform(1350,2000)/np.maximum(freq,1))**4)
            for delta in SHIFTS:
                x = pyworld.synthesize(pitch,warped*10**(delta*shelf/10),a,FS)
                # Repeated brief breaks, automatic fade to avoid discontinuities.
                mask = (np.arange(len(x))%int(FS*.60) < int(FS*.39)).astype(float)
                x *= np.convolve(mask,np.ones(160)/160,"same")
                for mic in ["ref",list(MICS)[1+person%4]]:
                    rows.append(dict(person=person,case=case,mic=mic,direction=direction,delta=delta,
                                     **extract(filtered(x,MICS[mic]))))
    return rows


def summary(df):
    weights=get_weights()
    ref,_=measure_probe(playback("desktop","ref",0))
    offsets={k:correction(ref,measure_probe(playback("desktop",k,0))[0],
                          same_output=True,same_setup=True) for k in MICS}
    for model,w in weights.items():
        df[model]=[score(row,w) for row in df.to_dict("records")]
        df[model+"_cal"]=[score(row,w,offsets[row["mic"]]) for row in df.to_dict("records")]
    start=df[df.case=="start"].set_index("person")
    print("Fixed alert threshold 4 contrast dB. Fractions use measurable pairs.")
    for case in ["repeat","different"]:
        for label,field,other in [("previous","joint",False),("same","wide",False),
                                  ("new input, skip","wide",True),("new input, matched sweep","wide_cal",True)]:
            s=df[(df.case==case)&((df.mic!="ref")==other)].copy()
            s["pred"]=s.person.map(start[field]) - s[field]
            valid=s.dropna(subset=["pred"])
            print(case,label,len(valid),"of",len(s))
            print("  amplitude     no feedback    wrong     right   median abs error")
            for amp,g in valid.groupby(valid.delta.abs()):
                vote=np.where(abs(g.pred)>=4,np.sign(g.pred),0)
                hit=vote*np.sign(g.delta.to_numpy()) if amp else -abs(vote)
                print(f"  {amp:3d}            {(vote==0).mean():.3f}        {(hit<0).mean():.3f}    "
                      f"{(hit>0).mean():.3f}     {np.median(abs(g.pred-g.delta)):.2f}")


            if field=="wide_cal":
                # Both practice directions, target 8 dB, tolerance 4 dB.
                # Only test for an overshoot when delivery moved in the goal direction.
                for amount in [8,14]:
                    target=valid[valid.delta.abs()==amount]
                    signed=target.pred*np.sign(target.delta)
                    print("  imposed",amount,"over 12",int((signed>12).sum()),"of",len(target),
                          "within 4-12",int(signed.between(4,12).sum()))


if __name__=="__main__":
    path=OUT/"attempts.csv"
    if not path.exists():
        r=reading(inventory())
        r=r[r["style"]=="regular"].pivot(index="speaker_uid",columns="text_id",values="audio_path")
        jobs=[(int(i[-3:]),a,b) for i,a,b in r.itertuples(name=None) if int(i[-3:])>70]
        with ProcessPoolExecutor(7) as ex:
            df=pd.DataFrame([row for group in ex.map(render,jobs) for row in group])
        df.to_csv(path,index=False)
    summary(pd.read_csv(path))
