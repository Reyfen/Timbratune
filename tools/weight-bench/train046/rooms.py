"""Evaluate the trained models against distinct measured room responses and new filter shapes."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import file_digest
import io
import time
import zipfile

import numpy as np
from scipy import signal
import soundfile as sf
from channels import measure,normalize
from acoustic import resample
from grid import ROOT
from prepare45 import manifest

ARCHIVE = ROOT/'mit-ir.zip'
SOURCE = 'https://mcdermottlab.mit.edu/Reverb/IRMAudio/Audio.zip'
DIGEST = '648e988c2b12b1df1d92abe78aff441d7cad65bee23dc91f6026d4506a389b70'
DIR = ROOT/'room-test'
EXTRA = ['response_a','response_b','wide','narrow','combined']


def assignment():
    with ARCHIVE.open('rb') as f:
        assert file_digest(f,'sha256').hexdigest()==DIGEST
    with zipfile.ZipFile(ARCHIVE) as archive:
        files = sorted(n for n in archive.namelist() if n.startswith('Audio/') and n.lower().endswith('.wav'))
    assert len(set(files))>=260
    # Each response is used with only one reader. Two responses per reader.
    print(len(files),'wave files in MIT audio zip')
    return np.random.default_rng(46717).permutation(files)[:260].reshape(-1,2)


def stimuli(x,paths):
    def filtered(v,low,high):
        sos = signal.butter(5,[low,high],btype='bandpass',fs=44100,output='sos')
        return normalize(signal.sosfilt(sos,v))
    with zipfile.ZipFile(ARCHIVE) as archive:
        for path in paths:
            ir,rate = sf.read(io.BytesIO(archive.read(path)))
            assert ir.ndim==1 and np.isfinite(ir).all()
            h = resample(ir,rate,44100)
            delay = np.argmax(abs(h))
            # Remove gross gain and propagation delay. Retain the relative room spectrum.
            room = signal.fftconvolve(x,h)[delay:delay+len(x)]
            room = normalize(room*np.linalg.norm(x)/np.linalg.norm(room))
            yield room
    yield filtered(x,160,5900)
    yield filtered(x,340,3300)
    yield filtered(room,160,5900)


def worker(job):
    i,key,path,irs = job
    dest = DIR/f'{i}.npz'
    if not dest.exists():
        x,sr = sf.read(path)
        waves = list(stimuli(resample(x,sr,44100),irs))
        measure(dest,key,EXTRA,waves)
    return i


def run():
    DIR.mkdir(exist_ok=True,parents=True)
    names = assignment()
    df = manifest().query("name=='libri'")
    start = time.monotonic()
    with ProcessPoolExecutor(2) as pool:
        for i in pool.map(worker,[(r.i,r.key,r.path,names[r.i]) for r in df.itertuples()]):
            if i%10==0 or i==len(df)-1:
                print(i+1,round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    run()
