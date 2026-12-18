"""Recreate the six matched WORLD controls used for rated speech in the prior panel."""
from concurrent.futures import ProcessPoolExecutor
from time import monotonic
import numpy as np
from light_intervene46 import TRIALS,prepared,render,waves
from pulse49 import features,DIR,KEEP,FS,save,resample


def task(i):
    path = DIR/f'edits/{i}.npz'
    if not path.exists():
        v = next(waves(i))
        a = prepared(v)
        rows = [features(resample(resample(render(v,mode,a),FS,44100),44100)) for mode in TRIALS[:6]]
        save(path,index=i,labels=TRIALS[:6],x=np.stack(rows))
    return i


def run(workers=4):
    start = monotonic()
    with ProcessPoolExecutor(workers) as pool:
        values = []
        for n,i in enumerate(pool.map(task,KEEP),1):
            with np.load(DIR/f'edits/{i}.npz') as raw:
                assert raw['index']==i and list(raw['labels'])==TRIALS[:6]
                values.append(raw['x'])
            if n%10==0 or n==len(KEEP):
                print(n,len(KEEP),round(monotonic()-start,1),flush=True)
        save(DIR/'edits/rated.npz',x=np.stack(values),ids=KEEP,labels=TRIALS[:6])


if __name__=='__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser()
    parser.add_argument('--workers',type=int,default=4)
    run(parser.parse_args().workers)
