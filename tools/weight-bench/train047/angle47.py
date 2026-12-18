"""Add the source views for 18 measured microphone configurations. No target access."""
from concurrent.futures import ProcessPoolExecutor
import time
import numpy as np
import soundfile as sf
from source47 import D,source,save
from angles46 import selection,waves,TEST,FOLDER,manifest,resample

PANEL = D/'panel'


def measure(job):
    i,key,path,devices = job
    signature = '|'.join([key,*devices])
    with np.load(FOLDER/f'{i}.npz') as raw:
        assert raw['key']==signature and list(raw['conditions'])==TEST
    dest = PANEL/f'angles/{i}.npz'
    if dest.exists():
        with np.load(dest) as z:
            assert z['key']==signature
        return i
    u,sr = sf.read(path)
    values = [source(resample(v,44100)) for v in waves(resample(u,sr,44100),devices)]
    save(dest,key=signature,vals=np.stack([r['vals'] for r in values]),
         valid=[r['valid'] for r in values])
    return i


def run():
    t = time.monotonic()
    order = selection()
    jobs = [(r.i,r.key,r.path,order[r.i]) for r in manifest().query("name=='libri'").itertuples()]
    with ProcessPoolExecutor(4) as pool:
        for i,k in enumerate(pool.map(measure,jobs),1):
            if i%10==0:
                print(i,round(time.monotonic()-t,1),flush=True)


if __name__=='__main__':
    run()
