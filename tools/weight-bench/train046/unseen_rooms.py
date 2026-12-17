"""Ten unused measured responses crossed with all 130 voices after choosing the four-way detector."""
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
import time
import zipfile

import numpy as np
import pandas as pd
import soundfile as sf
from channels import NAMES,measure
from rooms import ARCHIVE,EXTRA,stimuli,assignment
from room_fit import inputs,routing
from channel_fit import compare,evaluate
from prepare45 import manifest
from acoustic import resample
from grid import ROOT,save,population

DIR = ROOT/'unseen-rooms'
TEST = ['lobby','street','shower','hall','campus','bar','bike_path','bedroom','train','living_room']
MODELS = {'prior':[0,1],'band':[0,7],'room':[0,8],'measured':[10,11]}


def reserved():
    previous = set(assignment().ravel())
    with zipfile.ZipFile(ARCHIVE) as archive:
        files = sorted(n for n in archive.namelist() if n.startswith('Audio/') and n.lower().endswith('.wav'))
    selected = np.random.default_rng(46717).permutation(files)[260:]
    assert len(set(selected))==len(TEST) and not previous.intersection(selected)
    assert [int(name[7:10]) for name in selected]==[166,225,81,42,147,35,171,31,151,10]
    return selected


def capture(job):
    i,key,path,irs = job
    dest = DIR/f'{i}.npz'
    if not dest.exists():
        x,sr = sf.read(path)
        waves = list(islice(stimuli(resample(x,sr,44100),irs),len(irs)))
        measure(dest,key,TEST,waves)
    return i


def run():
    DIR.mkdir(exist_ok=True,parents=True)
    names = reserved()
    df = manifest().query("name=='libri'")
    start = time.monotonic()
    with ProcessPoolExecutor(4) as pool:
        for i in pool.map(capture,[(r.i,r.key,r.path,names) for r in df.itertuples()]):
            if i%10==0 or i==len(df)-1:
                print(i+1,round(time.monotonic()-start,1),flush=True)


def assemble():
    data,y,long = inputs()
    extra = []
    for r in population('weight').itertuples():
        with np.load(DIR/f'{r.i}.npz') as raw:
            assert raw['key']==r.key and list(raw['conditions'])==TEST
            extra.append({k:raw[k] for k in data})
    x = {k:np.concatenate([v,np.stack([a[k] for a in extra])],axis=1) for k,v in data.items()}
    return x,y,long


def check():
    import torch
    torch.set_num_threads(1)
    x,y,long = assemble()
    names = NAMES+EXTRA+TEST
    scores = compare(x,y,long,names,MODELS,DIR)
    scores['hard'] = routing(x,True,folder=DIR,paths_out=names,output='unseen-detector.csv')['hard']
    with np.load(ROOT/'measured-scores.npz') as prev:
        for key in ['prior','hard']:
            np.testing.assert_allclose(scores[key][:,:15],prev[key],atol=.00005)
    save(ROOT/'unseen-scores.npz',**scores)
    evaluate(scores,1+6*y,names,'unseen-rooms.csv')
    summary = pd.read_csv(ROOT/'unseen-rooms.csv')
    focus = summary[summary.condition.isin(TEST)&summary.model.isin(['prior','hard','032'])]
    print(focus.pivot(index='condition',columns='model',values=['correct','light','mae']).round(3))
    print(focus.groupby('model')[['correct','light','false_light','reversed','invalid','long']].sum())
    # Independent resampling of speakers and rooms, treating each as a cluster.
    label = np.digitize(y,[.4,.6])[:,None]
    def hit(key):
        return np.digitize(scores[key][:,15:],[3.4,4.6])==label
    adv = hit('hard').astype(float)-hit('prior')
    rng = np.random.default_rng(46622)
    a = rng.multinomial(130,np.full(130,1/130),10000)/130
    b = rng.multinomial(10,np.full(10,.1),10000)/10
    boot = np.sum((a@adv)*b,axis=1)
    lo,hi = np.quantile(boot,[.025,.975])
    result = pd.DataFrame([dict(voices=130,rooms=10,improved=(adv==1).sum(),worse=(adv==-1).sum(),
                                gain=adv.mean(),lo=lo,hi=hi)])
    print(result.round(3))
    result.to_csv(ROOT/'unseen-interval.csv',index=False)


if __name__=='__main__':
    run()
    check()
