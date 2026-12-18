"""Recreate pulse and harmonic measurements on ten existing virtual microphone paths."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from argparse import ArgumentParser
from linecache import getline
import numpy as np
import soundfile as sf
from channels import paths,NAMES
from grid import save,OUT,population
from panel47 import KEEP
from pulse49 import features
from acoustic import resample
from light_audio46 import read,measure,FIELDS
from freeze import verify

DEST = OUT/'weight0411/paths'
CUES = ['h1rel','tilt','low_high','corrected12']


def process(job):
    i,key = job
    dest = DEST/f'{i}.npz'
    if dest.exists():
        a = np.load(dest)
        assert a['key'].item()==key and list(a['names'])==NAMES
        return
    x,sr = sf.read(OUT/'libri'/(key+'.wav'))
    assert x.ndim==1
    pulse,measurements = [],[]
    for j,w in enumerate(paths(resample(x,sr,44100),key)):
        v = np.ascontiguousarray(resample(w,44100),float)
        pulse.append(features(v))
        if j<2:
            q = read(i,j)
        else:
            try:
                q = measure(v)
            except AssertionError as err:
                # The older diagnostic requires at least two stable frames. Keep that
                # path unavailable when support is insufficient, never replace by silence.
                tb = err.__traceback__.tb_next
                line = getline(tb.tb_frame.f_code.co_filename,tb.tb_lineno)
                if tb.tb_frame.f_code!=measure.__code__ or 'assert stable.sum()' not in line:
                    raise
                q = None
        values = np.full(len(CUES),np.nan)
        if q is not None:
            values = np.median(q['features'][q['support']][:,[FIELDS.index(k) for k in CUES]],axis=0)
        measurements.append(values)
    save(dest,key=key,names=NAMES,pulse=pulse,cues=measurements)


def run(workers):
    verify()
    DEST.mkdir(exist_ok=True,parents=True)
    jobs = [(int(i),key) for i,key in enumerate(population('weight').key) if i in KEEP]
    assert len(jobs)==125
    with ProcessPoolExecutor(workers) as pool:
        for i,t in enumerate(as_completed([pool.submit(process,j) for j in jobs]),1):
            t.result()
            if i%10==0 or i==len(jobs):
                print(i,'of',len(jobs),flush=True)


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('--workers',type=int,default=3)
    run(parser.parse_args().workers)
