"""Replay listener-rated spoken recordings through an unseen simulated microphone path."""
import soundfile as sf
from timbre_features import extract, session
from accuracy_speech import source
from confidence_noise import degrade, seed
from acoustic import OUT, FS, resample
from external import probe
import numpy as np


def main():
    d=source()[0]
    reg=session()
    dest=OUT/"repr_noisy_vi.npz"
    if dest.exists() and (OUT/"noisy_vi.csv").exists():
        return
    features={}
    def clips():
        for k in d.rec_id:
            x,rate=sf.read(OUT/"libri"/(k+".wav"))
            y=degrade(resample(x,rate,44100),"medium",seed(k)%4,k,k)
            features[k]=extract(resample(y,44100),reg)
            yield dict(rec_id=k),y
    if not (OUT/"noisy_vi.csv").exists():
        probe("noisy_vi",clips())
    else:
        for _ in clips():
            pass
    assert len(features)==130
    np.savez(dest,**features)


if __name__=="__main__":
    main()
