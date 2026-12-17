"""Cache only local microphone features, never listener ratings or audio in output reports."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import soundfile as sf

from acoustic import DATA, FS, OUT, inventory, resample, singing, features
from voice_frames import analyze
from songs import clips


def shelf_audio(x,key,tilt):
    y=x
    if tilt:
        # One randomly placed transition per phrase, independent of direction.
        rng=np.random.default_rng(sum((j+1)*ord(c) for j,c in enumerate(key)))
        corner=rng.uniform(1400,2400)
        f=np.fft.rfftfreq(len(x),1/FS)
        shelf=1/(1+(corner/np.maximum(f,1))**4)
        y=np.fft.irfft(np.fft.rfft(x)*10**(tilt*shelf/20),len(x))
    return y


def one(job):
    key,kind,path,start,end=job
    x,fs=sf.read(path)
    x=resample(x,fs)
    if kind=="hil":
        t,z=analyze(x,FS)
        keep=(t>=start)&(t<=end)
        return [(key,np.column_stack([t[keep],z[keep]]))]
    x=x[:8*FS]
    out=[]
    for tilt in ([0,-8,8] if kind in ("challenge","baseline") else [0]):
        y=shelf_audio(x,key,tilt)
        if kind=="baseline":
            out.extend(dict(key=key+f"_{tilt}",seconds=h,**features(y[:FS*h],FS)) for h in (2,4,8))
            continue
        if kind=="challenge":
            for h in (2,4,8):
                t,z=analyze(y[:h*FS],FS)
                out.append((f"{key}_{tilt}_{h}",np.column_stack([t,z])))
            continue
        t,z=analyze(y,FS)
        out.append((key,np.column_stack([t,z])))
    return out


def cache(name,jobs):
    dest=OUT/f"vf_{name}.npz"
    if dest.exists():
        return
    with ProcessPoolExecutor(5) as pool:
        out={key:z.astype("f") for group in pool.map(one,jobs,chunksize=8) for key,z in group}
    print(name,len(out),sum(len(x) for x in out.values()),flush=True)
    np.savez(dest,**out)


def rows(name):
    with np.load(OUT/f"vf_{name}.npz") as src:
        return {key:src[key].astype(float) for key in src.files}


def baseline(test):
    path=OUT/"vf_baseline.csv"
    if not path.exists():
        jobs=[(r.rec_id,"baseline",DATA/r.audio_path,0,0) for r in test.itertuples()]
        with ProcessPoolExecutor(5) as pool:
            pd.DataFrame([row for group in pool.map(one,jobs,chunksize=4) for row in group]).to_csv(path,index=False)


def main(train_only=False):
    OUT.mkdir(exist_ok=True)
    d=inventory()
    e=d[(d.source=="ears")&(d["style"]=="regular")]
    train=e[e.text_id.isin(["rainbow_03","rainbow_04","rainbow_05","rainbow_06","sentences_01","sentences_15"])&
            (e.speaker_uid.str[-3:].astype(int)<=48)]
    cache("train",[(r.rec_id,"train",DATA/r.audio_path,0,0) for r in train.itertuples()])
    if train_only:
        return
    seg=d.merge(pd.read_csv(DATA/"segments.csv"),on="rec_id")
    cache("hil",[(r.rec_id,"hil",DATA/r.audio_path,r.start_s,r.end_s) for r in seg.itertuples() if r.source=="hil"])
    test=e[e.text_id.isin(["sentences_16","sentences_17","sentences_18","sentences_19","sentences_20","sentences_21"])&
           (e.speaker_uid.str[-3:].astype(int)>48)]
    for name,q in [("challenge",test),
                   ("sing",singing(d).query("device=='behringer_b5'"))]:
        cache(name if name!="challenge" else "cropped",[(r.rec_id,name,DATA/r.audio_path,0,0) for r in q.itertuples()])
    baseline(test)
    dest=OUT/"vf_songs.npz"
    if not dest.exists():
        recordings={}
        for i in range(1,7):
            for r,x in clips(i):
                t,z=analyze(x,44100)
                recordings[r["rec_id"]]=np.column_stack([t,z]).astype("f")
            print("song",i,flush=True)
        np.savez(dest,**recordings)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-only",action="store_true",help="Only build the speech cache needed for the offline comparator")
    main(parser.parse_args().train_only)
