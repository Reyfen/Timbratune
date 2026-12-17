"""Paired speech and calibration playback through simulated acoustic paths only."""
import numpy as np
import pandas as pd
from scipy import signal
from acoustic import FS, OUT, BANDS, features, resample
from calibrate import take_names
from directions import train
from mic_check import setup, probe, measure_probe, correction, rms, score
from trials import table, modes
from acoustic import inventory
from validate import selected

# Illustrative frequency responses in dB. Not measurements of branded devices.
F = [0,80,150,300,600,1200,2400,4000,5500,8000]
SPEAKERS = dict(flat=[0]*10, desktop=[-18,-9,-3,1,1,-1,2,-1,-2,-5],
                phone=[-35,-28,-22,-12,-6,-2,4,0,-1,-5])
MICS = dict(ref=[0]*10, thin=[-20,-17,-12,-6,-2,0,2,2,3,3],
            bass=[7,7,5,4,3,1,-1,-2,-2,-2], dull=[1,1,1,0,1,0,-2,-6,-10,-14],
            presence=[-2,-2,0,0,-2,-1,5,2,-2,-3])


def filtered(x, levels):
    if not any(levels):
        return x
    h = signal.firwin2(513,F,10**(np.array(levels)/20),fs=FS)
    return signal.fftconvolve(x,h,mode="same")


def room(x, seed):
    if seed is None:
        return x
    rng = np.random.default_rng(seed)
    t = np.arange(int(.29*FS))/FS
    h = rng.normal(size=len(t))*np.exp(-t/.046)*.014
    h[0] = 1
    h[rng.integers(30,420,4)] += [.42,-.33,.23,.17]
    return signal.fftconvolve(x,h)[:len(x)]


def playback(speaker, mic, position, fault=""):
    x,_ = probe()
    y = filtered(room(filtered(x,SPEAKERS[speaker]),position),MICS[mic])
    if fault=="mute":
        y *= 0
    if fault=="suppression":
        y *= .001
    if fault=="gain change":
        y[len(y)//2:] *= 1.8
    if fault=="clipping":
        y = np.clip(y*40,-1,1)
    if fault=="narrow null":
        y = signal.sosfilt(signal.butter(6,[900,1500],fs=FS,btype="bandstop",output="sos"),y)
    level = .008 if fault=="background" else .00004
    y += level*np.random.default_rng(42).standard_normal(len(y))
    return np.pad(y,(678,0))


def get_weights():
    d=table("swings").dropna(subset=BANDS)
    v=modes(inventory())
    return {**selected(),"wide":train(d[d.person<=48],v[v.singer<=2],BANDS,0)}


def passages():
    for name in take_names():
        x = resample(np.fromfile(OUT/"inputs"/(name+"_usb.pcm"),"<f8"),44100)
        start = int(np.argmax(abs(x)>.08*abs(x).max()))
        x = x[start:start+12*FS]
        yield name,x*.15/max(abs(x))


def check_levels():
    rng = np.random.default_rng(12)
    quiet = .0002*rng.normal(size=FS)
    assert setup(None,None,skip=True) is None
    tests = []
    for name,x in passages():
        for ms in [250,400,800]:
            n = FS*ms//1000
            attempts = [x[k*FS:k*FS+n] for k in range(10)]
            # Keep pauses and failed fragments. No matching note or pitch sweep.
            for k in range(1,11):
                result = setup(quiet,attempts[:k])
                if result.accepted:
                    break
            tests.append((ms,k,result.accepted))
        assert not setup(quiet,[np.clip(50*x,-1,1)]).accepted
        assert not setup(quiet,[x*.0001]).accepted
        assert not setup(quiet*500,[x]).accepted
    df=pd.DataFrame(tests,columns=["ms","fragments","usable"])
    print("Default level check, eight USB performances")
    print(df.groupby("ms").agg({"fragments":["median","max"],"usable":"sum"}))
    assert not setup(quiet,[quiet]*12).accepted


def trials():
    weights=get_weights()
    inputs=dict(passages())
    paths={}
    for name,x in inputs.items():
        for channel in MICS:
            paths[name,channel] = features(filtered(x,MICS[channel]),FS)
    rows=[]
    for speaker in SPEAKERS:
        for location in range(8):
            ref,_=measure_probe(playback(speaker,"ref",location))
            for mic in list(MICS)[1:]:
                response,_=measure_probe(playback(speaker,mic,location))
                moved,_=measure_probe(playback(speaker,mic,location+80))
                swapped,_=measure_probe(playback("phone" if speaker!="phone" else "desktop",mic,location))
                if response is None or ref is None:
                    raise ValueError((speaker,location,mic))
                for kind,offset in [
                    ("skip",None),
                    ("assume flat speaker",response),
                    ("same playback",correction(ref,response,same_output=True,same_setup=True)),
                    ("moved unnoticed",correction(ref,moved,same_output=True,same_setup=True)),
                    ("output change unnoticed",correction(ref,swapped,same_output=True,same_setup=True))]:
                    for label,w in weights.items():
                        bias=0 if offset is None else float(w.reindex(BANDS,fill_value=0).to_numpy() @ offset)
                        for name in inputs:
                            err=score(paths[name,mic],w)-score(paths[name,"ref"],w)-bias
                            rows.append((speaker,kind,label,name,mic,location,abs(err)))
    df=pd.DataFrame(rows,columns=["speaker","method","score","performance","mic","room","error"])
    print("Mic error dB, paired with the same input without extra coloration")
    print(df.groupby(["score","method"]).error.quantile([.50,.90,1]).unstack().round(2))
    print("Wide model, median by speaker")
    print(df[df.score=="wide"].groupby(["speaker","method"]).error.median().unstack(0).round(2))
    for fault in ["mute","suppression","background","clipping","gain change","narrow null"]:
        response,reason=measure_probe(playback("desktop","thin",0,fault))
        print(fault,reason)
        assert response is None
    assert correction(ref,ref,same_output=False,same_setup=True) is None
    assert correction(ref,ref,same_output=True,same_setup=False) is None


if __name__=="__main__":
    check_levels()
    trials()
