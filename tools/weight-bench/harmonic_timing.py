"""Relative harmonic phases. Test against synchronized EGG and known toy open fractions."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import soundfile as sf
from scipy.stats import spearmanr
from voice_frames import analyze, COLUMNS
from acoustic import DATA, FS, OUT, inventory, resample
from contact_test import dataset, fit
from contact_limits import pulses
from virtual_mics import MICS, filtered

TIMING=[f"phase{i}" for i in range(12)]


def timing(x,times,hz):
    # Evaluate complex harmonics at the tracked F0, without integer FFT-bin rounding.
    # A second phase difference cancels a common polarity flip and a linear delay.
    # All products are computed within the same 50 ms window.
    n=np.arange(-400,400)
    frame=x[np.rint(times[:,None]*FS).astype(int)+n]
    frame=(frame-frame.mean(axis=1,keepdims=True))*np.hanning(800)
    osc=np.exp(-2j*np.pi/FS*hz[:,None]*n)
    basis=osc.copy()
    ph=[]
    for _ in range(8):
        v=(frame*basis).sum(axis=1)
        ph.append(v/np.maximum(abs(v),1e-10))
        basis*=osc
    z=np.stack(ph,axis=1)
    d=z[:,2:]*z[:,:-2]*(z[:,1:-1].conj()**2)
    return np.column_stack([d.real,d.imag])


def extract(job):
    path,t,hz=job
    x,rate=sf.read(DATA/path)
    return timing(resample(x,rate),t,hz)


def reference():
    d=dataset().sort_values(["key","time"]).reset_index(drop=True)
    file=OUT/"timing.npz"
    if not file.exists():
        paths=inventory().set_index("rec_id").audio_path
        jobs=[(paths[k],g.time.to_numpy(),200*2**g.log_pitch.to_numpy()) for k,g in d.groupby("key")]
        with ProcessPoolExecutor(5) as pool:
            z=np.vstack(list(pool.map(extract,jobs,chunksize=12)))
        np.savez(file,z=z,time=d.time.to_numpy(),keys=d.key.to_numpy(dtype=str))
    with np.load(file) as data:
        assert np.array_equal(data["time"],d.time) and np.array_equal(data["keys"],d.key)
        d[TIMING]=data["z"]
    return d


def toy():
    examples=[]
    for hz in [95,150,210,270,340,420]:
        for vowel in [(330,2180,2890),(475,1650,2550),(770,1250,2770),(350,920,2380)]:
            for close in [.11,.24]:
                for oq in [.42,.59,.76]:
                    x=pulses(hz,oq,close,vowel)
                    for mic in ["ref","thin","bass"]:
                        y=filtered(x,MICS[mic])
                        t,z=analyze(y,FS)
                        if len(z)<8:
                            continue
                        phase=timing(y,t,200*2**z[:,-1])
                        assert np.allclose(timing(-y,t,200*2**z[:,-1]),phase)
                        examples.append((hz,vowel,close,oq,mic,*np.median(np.column_stack([z,phase]),axis=0)))
    return pd.DataFrame(examples,columns=["hz","vowel","close","oq","mic"]+COLUMNS+TIMING)


def main():
    d=reference()
    test=d[d.speaker.str[-2:].astype(int)>6].copy()
    test["semitone"]=np.rint(test.log_pitch*12)
    simulated=toy()
    print("Within-speaker contact association and after centering in semitone bins")
    for name,cols in [("spectrum",COLUMNS),("phase",TIMING),("combined",COLUMNS+TIMING)]:
        reg=fit(d,cols)
        test["pred"]=reg.predict(test[cols].to_numpy())
        def rho(df):
            return spearmanr(df.pred,df.c35).statistic
        all_s=[]
        local=[]
        for who,x in test.groupby("speaker"):
            y=x[["pred","c35"]]
            all_s.append(rho(x))
            local.append(rho(y-y.groupby(x.semitone).transform("mean")))
        print(name,"by speaker F07-F10, M07-M10",np.round(all_s,3))
        print("median",round(np.median(all_s),3),"centered",round(np.median(local),3))
        simulated["score"]=reg.predict(simulated[cols].to_numpy())
        grid=simulated.pivot(index=["hz","vowel","close","mic"],columns="oq",values="score")
        delta=(grid[.42]-grid[.76]).dropna()
        print("Toy low vs high open fraction",len(delta),"ordered",round((delta>0).mean(),3))
        print((delta>0).groupby("hz").mean().round(2).to_dict())


if __name__=="__main__":
    main()
