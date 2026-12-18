"""Independent short calibration utterance and different test text, captured through matched virtual devices."""
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from time import monotonic
from argparse import ArgumentParser
import numpy as np
from frames49 import DIR, RATE, ears, save, source, measure, resample
from channels import paths
from angles46 import waves,selection
from confidence_noise import degrade

PROFILES = ['native','medium','close','headset','room','near-axis','off-axis']


def render(x,i,devices):
    yield x
    # Match the response and noise generator to the previously prepared EARS medium condition.
    key = f'long{i}'
    yield degrade(x,'medium',i%4,key,key)
    for j,w in enumerate(islice(paths(x,key),9)):
        if j in [4,7,8]:
            yield w
    for j,w in enumerate(waves(x,devices)):
        if j in [0,14]:
            yield w


def task(job):
    j,i,files,devices = job
    dest = DIR/f'cal/{j}.npz'
    if dest.exists():
        return j
    dest.parent.mkdir(parents=True,exist_ok=True)
    full,other = map(ears.source,files)
    start = (len(other)-3*RATE)//2
    # Apply each response before taking the three-second reference to retain any room tail.
    recordings = []
    for role,x in enumerate([other,full]):
        for u in render(x,i,devices):
            v = u/max(1.,abs(u).max()/.93)
            recordings.append(v[start:start+3*RATE] if role==0 else v)
    assert len(recordings)==2*len(PROFILES)
    temp = dest.with_name(f'inputs-{j}.npz')
    measure(temp,str(j),[f'part{k}' for k in range(len(recordings))],recordings)
    with np.load(temp) as f:
        extra = [source(np.ascontiguousarray(resample(v,RATE),float)) for v in recordings]
        save(dest,a=f['x'],h=f['reduced'],s=[v['vals'] for v in extra],
             support=[v['stable'].sum() for v in extra],seconds=[len(v)/RATE for v in recordings],
             devices=devices,labels=PROFILES,person=i)
    return j


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('--workers',type=int,default=2)
    args = parser.parse_args()
    devices = selection()
    work = [(j,i,files,devices[j]) for j,(i,files) in enumerate(ears.jobs())]
    start = monotonic()
    with ProcessPoolExecutor(args.workers) as pool:
        for i in pool.map(task,work):
            print(i+1,len(work),round(monotonic()-start,1),flush=True)
