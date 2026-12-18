"""AVID intensity and contact transfer. No use of effort labels for training here."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from time import monotonic
import io
import zipfile
import numpy as np
import pandas as pd
import soundfile as sf
from freeze import OUT,verify
from examples410 import OUT as ROOT,score
from confidence_noise import degrade

DIR = OUT/'weight046/avid'
CACHE = ROOT/'long'
TAGS = ['soft','normal','loud','veryloud']


def process(person):
    dest = CACHE/f'{person}.npz'
    if dest.exists():
        return
    waves = []
    with zipfile.ZipFile(DIR/'AVID.zip') as archive:
        for tag in TAGS:
            name = f'sp{person}_s1_para1_{tag}.wav'
            v,sr = sf.read(io.BytesIO(archive.read('AVID/Repository 2/PARA/'+name)))
            assert sr==44100 and v.ndim==1 and len(v)>10*sr
            seed = f'long-paragraph-{person}'
            waves.extend([v,degrade(v,'medium',person%4,seed,seed)])
    data = score(waves)
    with dest.with_suffix('.partial').open('wb') as file:
        np.savez(file,**data)
    dest.with_suffix('.partial').replace(dest)


def run():
    verify()
    meta = pd.read_csv(OUT/'weight046/avid-coverage.csv')
    meta = meta[(meta.session=='s1')&(meta.para=='para1')].set_index(['who','voice'])
    assert len(meta)==200 and meta.seconds.min()>10
    CACHE.mkdir(exist_ok=True)
    people = sorted(set(meta.index.get_level_values(0)))
    start = monotonic()
    with ProcessPoolExecutor(5) as pool:
        tasks = [pool.submit(process,k) for k in people]
        for j,t in enumerate(as_completed(tasks)):
            t.result()
            if (j+1)%5==0:
                print(j+1,len(tasks),round(monotonic()-start,1),flush=True)
    items = []
    for i in people:
        with np.load(CACHE/f'{i}.npz') as raw:
            items.append(dict(raw))
    result = {k:np.concatenate([x[k] for x in items]) for k in items[0]}
    ordered = meta.loc[[(i,tag) for i in people for tag in TAGS]]
    np.testing.assert_allclose(ordered.seconds,result['seconds'][::2],atol=.01)
    np.savez(ROOT/'long.npz',**result,c35=ordered.c35,c50=ordered.c50,people=people)


if __name__=='__main__':
    run()
