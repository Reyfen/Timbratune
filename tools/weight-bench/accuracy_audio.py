"""Preservation of whole-recording human ratings through a modelled recording path."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import numpy as np
import pandas as pd
from acoustic import OUT, FS, resample
from confidence_noise import degrade
from songs import clips
from voice_frames import analyze


def channel(song,level):
    dest=OUT/f"ratings_{level}_{song}.npz"
    if dest.exists():
        return
    runner=OUT/"032/probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll"
    data={}
    with TemporaryDirectory(dir=OUT) as tmp:
        folder=Path(tmp)
        for info,x in clips(song):
            key=info["rec_id"]
            singer=int(key.split("_")[0][2:])
            # Each singer keeps one device. Position and noise can differ per recording.
            y=degrade(x,level,singer%4,key,key)
            y.astype("<f8").tofile(folder/f"{key}.pcm")
            t,z=analyze(resample(y,44100),FS)
            data[key]=np.column_stack([t,z]).astype("f")
        print(level,song,"through .32",flush=True)
        subprocess.run(["dotnet",runner,tmp,tmp],cwd=runner.parent,check=True)
        for k in list(data):
            data[k+"_app"]=pd.read_csv(folder/f"{k}.csv").legacy.mean()
            assert np.isfinite(data[k+"_app"]) and len(data[k])>=180
    np.savez(dest,**data)


if __name__=="__main__":
    for song in range(1,7):
        channel(song,"medium")
