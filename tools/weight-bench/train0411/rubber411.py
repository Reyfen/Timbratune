"""Third pitch intervention for transfer only. No listener votes are assigned to edited audio."""
from concurrent.futures import ProcessPoolExecutor,as_completed
import subprocess
import numpy as np
from stress410 import inputs
from examples410 import score
from acoustic import resample
from source_features import track
from grid import save,OUT
from train043.controls import jobs,source
from freeze import verify

DEST = OUT/'weight0411/rubber'
STEPS = [0,-2.5,2.5]


def shift(v,st):
    filters = f'rubberband=pitch={2**(st/12):.10f}:formant=preserved:pitchq=quality'
    cmd = ['ffmpeg','-nostdin','-v','error','-f','f32le','-ar','44100','-ac','1','-i','pipe:0',
           '-af',filters,'-f','f32le','-ar','44100','-ac','1','pipe:1']
    p = subprocess.run(cmd,input=np.asarray(v,'<f4').tobytes(),stdout=subprocess.PIPE,timeout=90,check=True)
    u = np.frombuffer(p.stdout,'<f4').astype(float)
    assert abs(len(u)-len(v))<.2*44100 and np.isfinite(u).all() and np.linalg.norm(u)>0
    u *= np.linalg.norm(v)/np.linalg.norm(u)
    return u/max(1.,abs(u).max()/.93)


def work(task):
    name,j,paths = task
    path = DEST/f'{name}-{j}.npz'
    if path.exists():
        return
    signals = [source(info[0]) for info in paths] if name=='ears' else inputs(name,j)
    waves = [shift(v,st) for v in signals for st in STEPS]
    ok = []
    for v in waves:
        f,_ = track(resample(v,44100))
        ok.append(((f>=70)&(f<=600)).any())
    z = score([v for v,use in zip(waves,ok) if use])
    out = {}
    for k,a in z.items():
        out[k] = np.full((len(waves),*a.shape[1:]),np.nan)
        out[k][ok] = a
    save(path,**out)


def run():
    verify()
    DEST.mkdir(exist_ok=True,parents=True)
    tasks = [(name,j,None) for name,n in [('VVD',3),('DSFD',1),('devices',6)] for j in range(n)]
    people = list(jobs())
    assert [i for i,_ in people]==list(range(71,108))
    tasks += [('ears',k//3,[p for _,p in people[k:k+3]]) for k in range(0,len(people),3)]
    with ProcessPoolExecutor(4) as pool:
        for i,t in enumerate(as_completed([pool.submit(work,k) for k in tasks])):
            t.result()
            print(i+1,'of',len(tasks),flush=True)


if __name__=='__main__':
    run()
