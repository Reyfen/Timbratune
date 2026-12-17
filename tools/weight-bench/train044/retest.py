"""Repeat the source experiments across the exact ten 0.4.3 speech partitions."""
import numpy as np
import pandas as pd
import torch

from common import BANDS, ROOT, OLD, CASES, speech, features, report
from probability import audit, gaussian, nested_kernel
from networks import fit, select, SINGLE, PAIRS
from interventions import load, CASES as CHANGES
from acoustic_test import shifts

VARIANTS = {'raw':('raw',0.),'smooth':('smooth',0.),'reduced':('reduced',0.),
            'source':('source',0.),'resist':('reduced',20.),'strong':('reduced',80.),
            'resist_source':('source',20.),'ps_reduced':('ps_reduced',0.)}


def experiment():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(2)
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.25)
    f,y,g,long,folds = speech()
    f['ps_reduced'] = np.c_[f['ps'],f['reduced']]
    c = features('controls')
    aug = load()
    with np.load(OLD/'matrix.npz') as data:
        x = data['stress']
    c['ps_reduced'] = np.c_[c['frames'][:,1],np.sqrt(1500*2500/(x[:,2]*x[:,3])),c['reduced']]
    rng = np.random.default_rng(43300)
    w = y.repeat(2)
    kinds = SINGLE+PAIRS
    raw,calibrated,control,changed = {},{},{},{}
    partitions = []
    for r in range(10):
        group = (folds if not r else rng.permutation(np.arange(130)%5)).repeat(2)
        train = np.array([~np.isin(group,key) for key in kinds])
        methods = nested_kernel(f,w,long.repeat(2),group)
        for name,(feat,amount) in VARIANTS.items():
            alt = aug.get(feat)
            extra = c[feat] if alt is None else np.vstack([c[feat],alt.reshape(-1,alt.shape[-1])])
            result,p = fit(f[feat],w,long.repeat(2),train,device,extra=extra,shifts=alt,penalty=amount)
            full,inner = select(result,group,kinds)
            methods[name] = full[:,3],inner[:,:,3]
            control.setdefault(name,[]).append(p[:5,:370].mean(0))
            if alt is not None:
                rows = p[:5,370:].reshape(5,130,5)
                held = rows[group[::2],np.arange(130)]
                changed.setdefault(name,[]).append(held)
        for key in VARIANTS:
            if key not in ('raw','smooth'):
                methods['blend_'+key] = tuple(.5*(a+b) for a,b in zip(methods['043'],methods[key]))
        for name,(score,inner) in methods.items():
            pred = np.zeros((260,3))
            for k in range(5):
                tr,te = group!=k,group==k
                assert np.isfinite(inner[k,tr]).all() and np.isnan(inner[k,te]).all()
                pred[te] = gaussian(inner[k,tr],w[tr],score[te])
            raw.setdefault(name,[]).append(score)
            calibrated.setdefault(name,[]).append(pred)
            partitions.append(dict(repetition=r,model=name,right=(
                np.digitize(score[::2],BANDS)==np.digitize(y,BANDS)).sum()))
        print('Completed partition', r+1, device,flush=True)
    means = lambda d: {k:np.mean(v,axis=0) for k,v in d.items()}
    scores = means(raw)
    with np.load(OLD/'low-10/scores.npz') as ref:
        assert np.allclose(scores['043'],ref['acoustic-0'][:260],atol=1.e-6)
    report('repeated',scores,y,long)
    audit(y,means(calibrated),scores,'repeated-')
    pd.DataFrame(partitions).to_csv(ROOT/'partitions.csv',index=False)
    stress = means(control)
    with np.load(ROOT/'kernel-controls.npz') as data:
        for name in list(stress):
            if name not in ('raw','smooth'):
                stress['blend_'+name] = .5*(stress[name]+data['043'])
        stress['043'] = data['043']
    table = pd.DataFrame([dict(model=k,**shifts(v)) for k,v in stress.items()])
    table.to_csv(ROOT/'repeated-controls.csv',index=False)
    print(table[['model','words','medium','close','pops','low','high']].to_string(index=False))
    arr = []
    for key,p in means(changed).items():
        band = np.digitize(p,BANDS)
        for j,label in enumerate(CHANGES[1:],1):
            arr.append(dict(model=key,case=label,flips=(band[:,j]!=band[:,0]).sum(),
                            median_points=6*np.median(abs(p[:,j]-p[:,0]))))
    pd.DataFrame(arr).to_csv(ROOT/'invariance.csv',index=False)
    for name in ['reduced','resist','strong','source','resist_source']:
        feat,amount = VARIANTS[name]
        fit(f[feat],w,long.repeat(2),np.ones((1,260),bool),device,shifts=aug[feat],
            penalty=amount,save=ROOT/('final-'+name+'.npz'))


if __name__=='__main__':
    experiment()
