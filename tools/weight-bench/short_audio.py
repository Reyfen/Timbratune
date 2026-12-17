"""Paired section features for checking transfer to four-second windows."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import numpy as np
import pandas as pd
from acoustic import OUT, FS, resample
from confidence_noise import degrade
from songs import clips
from timbre_features import extract, session
from voice_frames import analyze
from confidence_listeners import LENGTH


def build(song,reg):
    dest=OUT/f"short_paired_{song}.npz"
    if dest.exists():
        return
    # Embeddings and 0.3.2 use all four seconds. Only spectral features
    # need to be recomputed for the two adjacent two-second windows.
    initial=OUT/f"short_features_{song}.npz"
    runner=OUT/"032/probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll"
    data={}
    if initial.exists():
        with np.load(initial) as f:
            data.update({k:f[k] for k in f.files if k.endswith(("_legacy","_clean","_medium"))})
    with TemporaryDirectory(dir=OUT) as tmp:
        folder=Path(tmp)
        for info,x in clips(song):
            k=info["rec_id"]
            y=degrade(x,"medium",int(k.split("_")[0][2:])%4,k,k)
            for i,start in enumerate(np.linspace(0,len(x)-LENGTH,8).astype(int)):
                key=f"{k}_{i}"
                segment=y[start:start+LENGTH]
                noisy=resample(segment,44100)
                if key+"_legacy" not in data:
                    clean=resample(x[start:start+LENGTH],44100)
                    data[key+"_clean"]=extract(clean,reg)[:192]
                    segment.astype("<f8").tofile(folder/f"{key}.pcm")
                    data[key+"_medium"]=extract(noisy,reg)[:192]
                chunks=[analyze(part,FS) for part in np.split(noisy,2)]
                data[key]=np.vstack([np.column_stack([t,z]) for t,z in chunks])
        print("Short sections",song,flush=True)
        if any(folder.glob("*.pcm")):
            subprocess.run(["dotnet",runner,tmp,tmp],cwd=runner.parent,check=True)
        for file in folder.glob("*.csv"):
            data[file.stem+"_legacy"]=pd.read_csv(file).legacy.mean()
    np.savez(dest,**data)


if __name__=="__main__":
    reg=session()
    for i in range(1,7):
        build(i,reg)
