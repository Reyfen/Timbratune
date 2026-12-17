"""Transfer the two pre-specified branch designs to Surrey measured microphone responses."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from hashlib import file_digest
import io
import time
import zipfile

import numpy as np
import pandas as pd
import soundfile as sf
from scipy import signal
from channels import NAMES,normalize,measure
from rooms import EXTRA
from room_fit import inputs,routing
from channel_fit import compare,evaluate
from unseen_rooms import MODELS
from prepare45 import manifest
from acoustic import resample
from grid import ROOT,save,population

ARCHIVE = ROOT/'Microphone_Impulse_Responses.zip'
FOLDER = ROOT/'angles'
AXES = list(product(['50cm','125cm','5m'],[0,45,90]))
TEST = [f'mic{m}_{d}_{a}' for m in [1,2] for d,a in AXES]
PREFIX = 'Microphone_Impulse_Responses/Normalised_IRs/'


def key(mic,d,a):
    label = f'{mic}_{d}'
    return PREFIX+f'{label}/32bit/{label}_{a}Deg_32bit.wav'


def selection():
    with ARCHIVE.open('rb') as src:
        assert file_digest(src,'md5').hexdigest()=='c66c4f46be850aa25022145431b93caa'
    with zipfile.ZipFile(ARCHIVE) as z:
        names = set(z.namelist())
    candidates = sorted({s[len(PREFIX):].split('_')[0] for s in names if s.startswith(PREFIX)})
    complete = [m for m in candidates if all(key(m,d,a) in names for d,a in AXES)]
    assert len(complete)>=15,complete
    rng = np.random.default_rng(46774)
    pool = rng.permutation(complete)
    first = np.arange(130)%len(pool)
    second = (first+1+np.arange(130)//len(pool))%len(pool)
    devices = pool[rng.permutation(np.column_stack([first,second]))]
    assert (devices[:,0]!=devices[:,1]).all()
    print(len(complete),'complete microphone and pattern combinations')
    return devices


def waves(x,devices):
    with zipfile.ZipFile(ARCHIVE) as z:
        for device in devices:
            for d,a in AXES:
                v,sr = sf.read(io.BytesIO(z.read(key(device,d,a))))
                assert v.ndim==1 and sr==48000
                ir = resample(v,sr,44100)
                delay = abs(ir).argmax()
                u = signal.fftconvolve(x,ir)[delay:delay+len(x)]
                # Hold speech energy constant, keeping changes in frequency response.
                yield normalize(u*np.linalg.norm(x)/np.linalg.norm(u))


def task(job):
    i,name,path,devices = job
    dest = FOLDER/f'{i}.npz'
    signature = '|'.join([name,*devices])
    if not dest.exists():
        u,sr = sf.read(path)
        measure(dest,signature,TEST,list(waves(resample(u,sr,44100),devices)))
    return i


def run(devices):
    FOLDER.mkdir(exist_ok=True,parents=True)
    t = time.monotonic()
    work = [(r.i,r.key,r.path,devices[r.i]) for r in manifest().query("name=='libri'").itertuples()]
    with ProcessPoolExecutor(4) as pool:
        for i,k in enumerate(pool.map(task,work),1):
            if i%10==0 or i==1:
                print(i,len(work),round(time.monotonic()-t,1),flush=True)


def check(devices):
    import torch
    torch.set_num_threads(1)
    data,y,long = inputs()
    extra = []
    for r in population('weight').itertuples():
        with np.load(FOLDER/f'{r.i}.npz') as raw:
            assert raw['key']=='|'.join([r.key,*devices[r.i]]) and list(raw['conditions'])==TEST
            extra.append({k:raw[k] for k in data})
    x = {k:np.concatenate([v,np.stack([a[k] for a in extra])],axis=1) for k,v in data.items()}
    names = NAMES+EXTRA+TEST
    scores = compare(x,y,long,names,MODELS,FOLDER)
    scores.update(routing(x,True,FOLDER,names,'angle-detector.csv',diagnose=True))
    with np.load(ROOT/'branches-scores.npz') as prev:
        for name in ['prior','hard','guarded']:
            np.testing.assert_allclose(scores[name][:,:15],prev[name][:,:15],atol=.00005)
    save(ROOT/'angle-scores.npz',**scores)
    evaluate(scores,1+6*y,names,'angle-rooms.csv')
    df = pd.read_csv(ROOT/'angle-rooms.csv')
    df = df[df.condition.isin(TEST)&df.model.isin(['032','040','prior','hard','guarded','acoustic_only'])]
    df['distance'] = df.condition.str.split('_').str[1]
    df['angle'] = df.condition.str.split('_').str[2]
    for group in [['model'],['model','angle'],['model','distance']]:
        stat = df.groupby(group).agg(dict(correct='sum',light='sum',false_light='sum',
                    long='sum',rare='sum',reversed='sum',invalid='sum',flips='sum',mae='mean'))
        print(stat.round(3).to_string())


if __name__=='__main__':
    devices = selection()
    run(devices)
    check(devices)
