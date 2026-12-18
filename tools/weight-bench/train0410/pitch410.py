"""Independent time-domain pitch intervention on the long EARS controls only."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from time import monotonic
import sys
import numpy as np
from examples410 import OUT,score
from freeze import verify
from train043.controls import jobs,source

CACHE = OUT/'psola'


def manipulate(v,st):
    sys.path.insert(0,str(OUT/'packages'))
    import parselmouth
    from parselmouth.praat import call
    sound = parselmouth.Sound(v,sampling_frequency=44100)
    manip = call(sound,'To Manipulation',.01,70,600)
    pitch = call(manip,'Extract pitch tier')
    call(pitch,'Multiply frequencies',sound.xmin,sound.xmax,2**(st/12))
    call([pitch,manip],'Replace pitch tier')
    result = call(manip,'Get resynthesis (overlap-add)').values[0].copy()
    assert abs(len(result)-len(v))<=2 and np.isfinite(result).all()
    result *= np.linalg.norm(v)/np.linalg.norm(result)
    return result/max(1.,abs(result).max()/.93)


def work(batch):
    destination = CACHE/f'{batch[0][0]}.npz'
    if destination.exists():
        return
    waves = []
    for _,paths in batch:
        v = source(paths[0])
        waves.extend([manipulate(v,k) for k in [0,-3,3]])
    result = score(waves)
    with destination.with_suffix('.partial').open('wb') as file:
        np.savez(file,**result)
    destination.with_suffix('.partial').replace(destination)


def run():
    verify()
    CACHE.mkdir(exist_ok=True)
    tasks = list(jobs())
    assert [i for i,_ in tasks]==list(range(71,108))
    batches = [tasks[j:j+3] for j in range(0,len(tasks),3)]
    start = monotonic()
    with ProcessPoolExecutor(3) as pool:
        for j,t in enumerate(as_completed([pool.submit(work,k) for k in batches])):
            t.result()
            print(j+1,len(batches),round(monotonic()-start,1),flush=True)
    parts = []
    for batch in batches:
        with np.load(CACHE/f'{batch[0][0]}.npz') as raw:
            parts.append(dict(raw))
    result = {k:np.concatenate([v[k] for v in parts]) for k in parts[0]}
    assert result['x'].shape==(111,530)
    np.savez(OUT/'psola.npz',**result)


if __name__=='__main__':
    run()
