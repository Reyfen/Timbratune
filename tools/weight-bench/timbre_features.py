"""Research-only, fixed feature extractor for public performances and listener-rated speech."""
from pathlib import Path
import hashlib
import numpy as np
import onnxruntime as rt
import pandas as pd
import soundfile as sf
from acoustic import OUT, FS, resample
from songs import clips
from confidence_noise import degrade

MODEL=OUT/"camp.onnx"
SHA="53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b"
URL=("https://huggingface.co/csukuangfj/speaker-embedding-models/resolve/"
     "7829dca2f727a909e19d85983779c16db91a8f98/3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx")


def session():
    if not MODEL.exists():
        import requests
        data=requests.get(URL,timeout=90).content
        if hashlib.sha256(data).hexdigest()!=SHA:
            raise ValueError("Unexpected model data")
        MODEL.write_bytes(data)
    if hashlib.sha256(MODEL.read_bytes()).hexdigest()!=SHA:
        raise ValueError("Model checksum failed")
    opt=rt.SessionOptions()
    opt.intra_op_num_threads=2
    opt.inter_op_num_threads=1
    return rt.InferenceSession(str(MODEL),opt,providers=["CPUExecutionProvider"])


def melbank():
    # 80 mel triangles, 25 ms Povey window, 10 ms hop and framewise pre-emphasis.
    f=np.log1p(np.fft.rfftfreq(512,1/FS)/700)
    points=np.linspace(np.log1p(20/700),f[-1],82)
    return np.maximum(0,1-abs(f[:,None]-points[None,1:-1])/(points[1]-points[0]))


BANK=melbank()


def extract(x,reg):
    if len(x)<400:
        raise ValueError("Insufficient samples")
    a=np.lib.stride_tricks.sliding_window_view(x,400)[::160]
    a=a-a.mean(axis=1,keepdims=True)
    a-=.97*np.column_stack([a[:,0],a[:,:-1]])
    power=abs(np.fft.rfft(a*np.hanning(400)**.85,n=512))**2
    mel=np.log(np.maximum(power@BANK,1.e-7))
    loud=np.log(np.mean(power,axis=1)+1.e-10)
    used=loud>np.quantile(loud,.9)-4.5
    work=mel[used]
    # Store only local, research-only summaries of timbre. No identities inferred.
    means=np.percentile(work,[20,50,80],axis=0)
    # Pool equally spaced speech windows, avoiding silent passages.
    n=min(len(a),350)
    starts=np.unique(np.linspace(0,len(a)-n,min(12,1+len(a)//300)).astype(int))
    if len(starts)>1:
        keep=[i for i in starts if used[i:i+n].sum()>n*.25]
        if keep:
            starts=keep
    windows=np.stack([mel[i:i+n] for i in starts])
    windows-=windows.mean(axis=1,keepdims=True)
    out=reg.run(None,{"x":windows.astype("f")})[0]
    out/=np.linalg.norm(out,axis=1,keepdims=True)
    return np.r_[out.mean(axis=0),out.std(axis=0),means[1],means[2]-means[0]]


def main():
    reg=session()
    dest=OUT/"repr_reading.npz"
    if not dest.exists():
        feats={}
        for p in (OUT/"libri").glob("*.wav"):
            x,rate=sf.read(p)
            feats[p.stem]=extract(resample(x,rate),reg)
        assert len(feats)==130
        np.savez(dest,**feats)
        print("speech",len(feats),flush=True)
    for i in range(1,7):
        dest=OUT/f"repr_songs_{i}.npz"
        if dest.exists():
            continue
        feats={}
        for r,y in clips(i):
            k=r["rec_id"]
            feats[k]=extract(resample(y,44100),reg)
            noise=degrade(y,"medium",int(k.split("_")[0][2:])%4,k,k)
            feats[k+"_medium"]=extract(resample(noise,44100),reg)
        np.savez(dest,**feats)
        print("song",i,len(feats),flush=True)


if __name__=="__main__":
    main()
