"""Offline file comparison. No microphone access or personalization stored."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import numpy as np
import soundfile as sf
from channels import measure,resample
from source47 import source
from inner48 import DIR
from replay47 import Replay
from stack48 import NAMES
from gates48 import predict,design


def analyze(filename):
    data,sr = sf.read(filename,always_2d=True)
    u = resample(data.mean(1),sr,44100)
    size = 10*44100
    waves = [u]
    if len(u)>=3*size:
        waves.extend([u[i:i+size] for i in np.linspace(0,len(u)-size,3).astype(int)])
    with TemporaryDirectory(dir=DIR) as tmp:
        dest = Path(tmp)/'inputs.npz'
        measure(dest,'demo',[f'w{j}' for j in range(len(waves))],waves)
        s = np.stack([source(np.ascontiguousarray(resample(v,44100),float))['vals'] for v in waves])
        with np.load(dest) as f:
            engine = Replay(f['x'],f['reduced'],s)
            scores = np.stack([engine.predict(k) for k in NAMES],axis=-1)
            x = design(scores,f['x'],s,[len(v)/44100 for v in waves])
    with np.load(DIR/'gate.npz') as f:
        return predict(x,dict(f))


if __name__=='__main__':
    p,w = analyze(sys.argv[1])
    print('Research ratings from 1 (light) to 7 (heavy). The three columns give influence, not confidence.')
    print('Method                    Full    Split  Focus   Even     Three 10s sections if available')
    for key in ['split','focus','even','all','neural-quality','linear-quality','stable-linear-quality','duration','time-linear']:
        ratio = ' '.join(f'{v:6.1%}' for v in w[key][0])
        parts = '' if len(p[key])==1 else f'{p[key][1:].mean():.3f}'
        print(f'{key:<24} {p[key][0]:.3f}   {ratio}     {parts}')
