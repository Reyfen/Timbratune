"""Cross-fit on 2 or 5 channel types, test on 10. Only the speaker's own path is available."""
import time
import numpy as np
import pandas as pd
import torch
from common import speech,kernel,weights,ridge
from networks import fit
from grid import ROOT,population,save,BANDS
from channels import NAMES,DIR
from assess import weight_info
from classical import masks

# Each extra training group pairs a copy of the original with a different intervention.
# The same number of recordings must have equal total influence across arms.
ARMS = {'prior':[0,1],'aug':[0,1,0,4,0,5,0,6]}


def get_inputs():
    rows = []
    meta = population('weight')
    for row in meta.itertuples():
        with np.load(DIR/f'{row.i}.npz') as raw:
            assert raw['key']==row.key and list(raw['conditions'])==NAMES
            rows.append({k:raw[k] for k in ['v032','v040','x','reduced']})
    data = {k:np.stack([r[k] for r in rows]) for k in rows[0]}
    ref,y,_,long,_ = speech()
    np.testing.assert_allclose(data['reduced'][:,:2].reshape(260,-1),ref['reduced'],atol=.00002)
    # Use the exact historical CAM input on both reference paths.
    cam = ref['acoustic'][:,182:]
    a = data['x'][:,:2,182:].reshape(260,-1)
    assert np.min(np.sum(cam*a,axis=1)/np.linalg.norm(a,axis=1)/np.linalg.norm(cam,axis=1))>.998
    data['x'] = data['x'].astype(float)
    data['x'][:,:2] = ref['acoustic'].reshape(130,2,-1)
    return data,y,long


def compare(data,y,long,names=NAMES,arms=ARMS,folder=DIR):
    index = np.arange(len(y)*len(names)).reshape(len(y),-1)
    z = data['x'].reshape(index.size,-1)
    h = data['reduced'].reshape(index.size,-1)
    scores = {'032':data['v032'],'040':data['v040']}
    t0 = time.monotonic()
    for arm,cols in arms.items():
        size = len(cols)
        ids = index[:,cols].ravel()
        scores[arm+'_harmonics'] = np.zeros(index.shape)
        scores[arm+'_acoustic'] = np.zeros(index.shape)
        for rep in range(10):
            with np.load(ROOT/f'fusion/{rep}.npz') as old:
                group = old['group'][::2]
                reference = old['044'][0].reshape(len(y),2)
            dest = folder/f'{arm}-{rep}.npz'
            if dest.exists():
                with np.load(dest) as cache:
                    values = {k:cache[k] for k in ['harmonics','acoustic']}
            else:
                training = masks(group.repeat(size))
                _,pred = fit(h[ids],y.repeat(size),long.repeat(size),training,'cpu',extra=h)
                values = {k:np.zeros_like(index,dtype=float) for k in ['harmonics','acoustic']}
                for k in range(5):
                    train = ids[training[k]]
                    test = index[group==k].ravel()
                    assert not np.intersect1d(train//len(names),test//len(names)).size
                    subjects = train//len(names)
                    assert np.array_equal(subjects[::2],subjects[1::2])
                    # Pack complete pairs contiguously, including repeated original recordings.
                    a = z[np.r_[train,test]]
                    tr = np.arange(len(train))
                    te = np.arange(len(train),len(a))
                    gram = sum(kernel(x,tr) for x in [a[:,:22],a[:,22:182],a[:,182:]])/3
                    w = weights(y[subjects],long[subjects])
                    value = ridge(gram,tr,te,y[subjects],w,1.5*size/2)
                    values['acoustic'][group==k] = 1+6*value.reshape(-1,len(names))
                    values['harmonics'][group==k] = 1+6*pred[k,test].reshape(-1,len(names))
                save(dest,**values)
            if arm=='prior':
                np.testing.assert_allclose(reference,.5*(values['acoustic']+values['harmonics'])[:,:2],atol=.00005)
            for name,p in values.items():
                scores[arm+'_'+name] += p*.1
            print(arm,rep,round(time.monotonic()-t0,1),flush=True)
        scores[arm] = .5*(scores[arm+'_acoustic']+scores[arm+'_harmonics'])
    if 'aug' in arms:
        scores['aug_harmonics_only'] = .5*(scores['prior_acoustic']+scores['aug_harmonics'])
        scores['aug_kernel_only'] = .5*(scores['aug_acoustic']+scores['prior_harmonics'])
    return scores


def evaluate(scores,truth,names=NAMES,output="channels.csv"):
    long,rare = weight_info()
    zone = np.digitize(truth,BANDS)
    result = []
    for model,z in scores.items():
        raw = model in ['032','040']
        pred = np.digitize(z,[10.,12.5] if raw else BANDS)
        if raw:
            pred[(z<0)|(z>=20)|~np.isfinite(z)] = -1
        else:
            assert np.isfinite(z).all()
        hit = pred==zone[:,None]
        for j,name in enumerate(names):
            p = pred[:,j]
            change = p!=pred[:,0]
            right = hit[:,j]
            result.append(dict(model=model,condition=name,correct=right.sum(),
                               balanced=np.mean([right[zone==i].mean() for i in range(3)]),
                               light=right[zone==0].sum(),false_light=((p==0)&(zone!=0)).sum(),
                               long=right[long].sum(),rare=right[rare].sum(),invalid=(p==-1).sum(),
                               reversed=((p>=0)&(abs(p-zone)==2)).sum(),flips=change.sum(),
                               lost=(hit[:,0]&~right).sum(),gained=(~hit[:,0]&right).sum(),
                               mae=np.nan if raw else abs(z[:,j]-truth).mean(),
                               shift=np.nan if raw else np.median(abs(z[:,0]-z[:,j]))))
    report = pd.DataFrame(result)
    report.to_csv(ROOT/output,index=False)
    print(report.query("model in ['032','prior','aug']").round(3).to_string(index=False),flush=True)


if __name__=='__main__':
    torch.set_num_threads(1)
    data,y,long = get_inputs()
    scores = compare(data,y,long)
    save(ROOT/'channel-scores.npz',**scores)
    evaluate(scores,1+6*y)
