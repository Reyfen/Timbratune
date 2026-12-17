"""Recheck each outer fold's 25 distinct treatments under alternative training objectives."""
import argparse
import time
import numpy as np
import pandas as pd
import torch
from nets import fit,setup
from grid import ROOT,TARGETS,inputs,folds,population,save,PRIOR
from assess import metrics

OBJECTIVES = ['default','absolute','pairs','uncertainty','range','mic','rare','no_pair','rare_pairs']


def partitions(target,k,rep):
    # Repartition only the four development folds. Outer speakers never move.
    outer = folds(target)
    speaker = population(target).speaker.to_numpy()
    cols = np.flatnonzero(outer!=k)
    people,ids = np.unique(speaker[cols],return_inverse=True)
    split = np.random.default_rng(46500+rep).permutation(len(people))%4
    masks = np.zeros((4,len(outer)),bool)
    masks[:,cols] = split[ids][None]!=np.arange(4)[:,None]
    assert not masks[:,outer==k].any()
    assert np.all(masks[:,cols].sum(0)==3)
    return masks.repeat(2,axis=1)


def experiment(target,device,reps):
    x,y = inputs(target)
    group = folds(target)
    shortlist = pd.read_csv(ROOT/f'{target}-shortlist.csv')
    objectives = OBJECTIVES if target=='weight' else OBJECTIVES[:6]
    print('starting',target,flush=True)
    start = time.monotonic()
    size = 5 if target=='weight' else (1 if len(y)>500 else 2)
    for k in range(5):
        configs = shortlist[shortlist.fold==k].config.values
        assert len(set(configs))==25
        test = np.flatnonzero(group.repeat(2)==k)
        masks = np.concatenate([partitions(target,k,r) for r in range(reps)])
        for j,i in enumerate(configs):
            path = ROOT/'objectives'/target/f'{k}-{i}.npz'
            if path.exists():
                with np.load(path) as old:
                    if old['default'].shape[0]==reps and set(objectives)<=set(old.files):
                        continue
            z = x[:,:,i].reshape(2*len(y),-1).astype(float)
            results = {}
            for name in objectives:
                raw = []
                for off in range(0,len(masks),size*4):
                    kwargs = dict(objective=name,penalty={'mic':2.,'no_pair':0.}.get(name,.35))
                    p = fit(z,y.repeat(2),masks[off:off+size*4],target,'residual',device,
                            seed=46272+off,**kwargs)
                    raw.append(p[:,:,test])
                results[name] = np.concatenate(raw).reshape(reps,4,3,-1).mean((1,2))
            save(path,**results)
            if j%5==4:
                print(target,k,j+1,round(time.monotonic()-start,1),flush=True)
    values = {name:np.zeros((25,reps,len(y)*2)) for name in objectives}
    for k in range(5):
        test = np.flatnonzero(group.repeat(2)==k)
        for j,i in enumerate(shortlist[shortlist.fold==k].config.values):
            with np.load(ROOT/'objectives'/target/f'{k}-{i}.npz') as raw:
                for name in objectives:
                    values[name][j][:,test] = raw[name]
    mean = {key:v.mean((0,1)).reshape(-1,2) for key,v in values.items()}
    save(ROOT/f'{target}-objectives.npz',**mean)
    rows = metrics(np.stack(list(mean.values())),y,target)
    rows.insert(0,'method',list(mean))
    rows['training_sd'] = [v.mean(0).std(0).mean() for v in values.values()]
    rows.to_csv(ROOT/f'{target}-objectives.csv',index=False)
    print(rows.round(3).to_string(index=False),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--reps',type=int,default=10)
    parser.add_argument('--targets',nargs='+',default=TARGETS)
    args = parser.parse_args()
    device = setup()
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.29)
    for target in args.targets:
        experiment(target,device,args.reps)
