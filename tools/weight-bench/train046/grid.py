"""Factor definitions. Each index always refers to the same signal treatment."""
from pathlib import Path
from itertools import product
import numpy as np
import pandas as pd

BENCH = Path(__file__).resolve().parents[1]
OUT = BENCH/'obj'
ROOT = OUT/'weight046'
PRIOR = OUT/'weight045'
TARGETS = ['weight','size','impression','breath','contact']
PITCH = ['original','flat_median','shift_median_160','fixed_160']
LPC = [0,1/3,2/3,1]
FACTORS = dict(
    weight=dict(pitch=PITCH,tract=LPC,smoothing=[0,.85,1.6]),
    size=dict(pitch=PITCH,tilt=[0,.5,1],blur_hz=[50,100,175]),
    impression=dict(subtract=[0,.5,1],equalize=[0,.3,.6],dereverb=[0,.32]),
    breath=dict(tract=[0,.5,1],subtract=[0,.5,1],cycles=[4,6,10]),
    contact=dict(align=['nominal','peak','fall'],tract=LPC,cycles=[2,4,8]))
for axes in FACTORS.values():
    axes.update(gain=['recorded','rms','local'],gate=['all','stable'])
GRID = {k:list(product(*v.values())) for k,v in FACTORS.items()}
assert list(map(len,GRID.values()))==[288,216,108,162,216]
CORPUS = dict(zip(TARGETS,['libri','vtr','libri','pvqd','ptdb']))
BANDS = [3.4,4.6]


def definition(target):
    return pd.DataFrame(GRID[target],columns=list(FACTORS[target])).rename_axis('config')


def save(path,**values):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_suffix('.partial')
    with tmp.open('wb') as f:
        np.savez(f,**values)
    tmp.replace(path)


def population(target):
    df = pd.read_csv(PRIOR/'manifest.csv')
    return df[df.name==CORPUS[target]].reset_index(drop=True)


def folds(target,rep=0):
    df = population(target)
    if CORPUS[target]=='libri' and rep==0:
        with np.load(OUT/'kit-build/WeightLab/data/corpus.npz') as data:
            group = data['fold'][264:524:2].astype(int)
            assert np.allclose(data['y'][264:524:2],(df.weight.values-1)/6)
    else:
        speaker = pd.factorize(df.speaker)[0]
        rng = np.random.default_rng(46000+rep)
        group = rng.permutation(np.arange(speaker.max()+1)%5)[speaker]
    assert pd.Series(group).groupby(df.speaker).nunique().max()==1
    return group


def inputs(target,sequence=False):
    df = population(target)
    values = []
    for row in df.itertuples():
        with np.load(ROOT/'inputs'/row.name/f'{row.i}.npz') as raw:
            assert raw['key'].item()==row.key
            values.append(raw[target+('_sequence' if sequence else '')])
    x = np.stack(values)
    if not sequence:
        assert x.shape[2]==len(GRID[target])
    return x,df[target].to_numpy(float)
