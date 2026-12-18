"""Replay the archived release on all dual-microphone sentences. Keep local aggregates only."""
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd
import soundfile as sf
from order032 import DLL,TEMP,resample
from freeze import DEST,verify

ROOT = DEST/'disagreements'


def measure(frame):
    d = frame[np.isfinite(frame.legacy)].copy()
    raw = d.h1-d.a3
    x = d.legacy
    # Match the release pole correction, isolating the terms for each formant.
    def gain(freq,k):
        r = np.exp(-np.pi*d['b'+k]/44100)
        angle = 2*np.pi*d['f'+k]/44100
        def term(w):
            return r*r-2*r*np.cos(w)+1
        z = 2*np.pi*freq/44100
        return 10*np.log10(term(angle)**2/(term(angle+z)*term(angle-z)))
    parts = [gain(d.k3*d.f0,k)-gain(d.f0,k) for k in '123']
    np.testing.assert_allclose(raw+sum(parts),x,atol=1.e-6)
    return dict(legacy=x.mean(),raw=raw.mean(),c1=parts[0].mean(),c2=parts[1].mean(),c3=parts[2].mean(),
                median=x.median(),iqr=x.quantile(.75)-x.quantile(.25),
                half1=x[d.time<=d.time.max()/2].mean(),half2=x[d.time>d.time.max()/2].mean(),
                f0=d.f0.median(),f1=d.f1.median(),f3=d.f3.median(),frames=len(x))


def extract(items):
    with TemporaryDirectory(dir=ROOT) as folder:
        path = Path(folder)
        (path/'out').mkdir()
        for i,k in enumerate(items):
            x,sr = sf.read(k)
            resample(x,sr,44100).astype('<f8').tofile(path/f'u{i}.pcm')
        subprocess.run(['dotnet',str(DLL),str(path),str(path/'out')],cwd=DLL.parent,check=True)
        rows = []
        for i,k in enumerate(items):
            val = measure(pd.read_csv(path/'out'/f'u{i}.csv'))
            if (TEMP/f'{k.stem}.txt').exists():
                np.testing.assert_allclose(val['legacy'],float((TEMP/f'{k.stem}.txt').read_text()),atol=1.e-7)
            rows.append(dict(id=k.stem,**val))
    return rows


if __name__=='__main__':
    verify()
    ROOT.mkdir(parents=True,exist_ok=True)
    jobs = [DEST/'vctk'/f'{k}.flac' for k in pd.read_csv(DEST/'vctk-scores.csv').id]
    with ThreadPoolExecutor(5) as pool:
        rows = []
        for result in pool.map(extract,[jobs[j:j+16] for j in range(0,len(jobs),16)]):
            rows.extend(result)
            if len(rows)%160==0:
                print(len(rows),flush=True)
    pd.DataFrame(rows).to_csv(ROOT/'frames.csv',index=False)
    print('Replayed',len(rows))
