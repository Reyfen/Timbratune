"""Learn the acoustic change introduced by a channel before estimating vocal weight."""
from tempfile import TemporaryDirectory
from pathlib import Path
import time
import numpy as np
import pandas as pd
from scipy.special import expit
import torch
from common import weights
from frozen46 import gram,coefficients
from networks import fit
from grid import ROOT,population,save
from unseen_rooms import assemble,TEST,NAMES,EXTRA
from angles46 import FOLDER,selection,TEST as ANGLES
from channel_fit import evaluate
from classical import masks

DEV = [0,1,4,5,6,7,8,10,11]
NAMES_ALL = NAMES+EXTRA+TEST+ANGLES
CACHE = ROOT/'restore'


def inputs():
    data,y,long = assemble()
    devices = selection()
    extra = []
    for r in population('weight').itertuples():
        with np.load(FOLDER/f'{r.i}.npz') as raw:
            assert raw['key']=='|'.join([r.key,*devices[r.i]]) and list(raw['conditions'])==ANGLES
            extra.append(np.c_[raw['x'],raw['reduced']])
    z = np.concatenate([data['x'],data['reduced']],2)
    return np.concatenate([z,np.stack(extra)],1),y,long


def corrections(x,te):
    # All training inputs are paired with the original of the SAME utterance.
    # No vote, held-out example, room ID or test-time reference enters this mapping.
    yield 'unchanged',te
    for goal in ['dry','mixed']:
        raw = x[:,DEV]
        b = x[:,0] if goal=='dry' else x[:,:2].mean(1)
        u = raw.reshape(-1,raw.shape[-1])
        diff = b.repeat(len(DEV),0)-u
        mu,sd = u.mean(0),u.std(0).clip(.01)
        z = ((u-mu)/sd).clip(-5,5)
        v = ((te-mu)/sd).clip(-5,5)
        avg = diff.mean(0)
        A = z.T@z/len(z)
        B = z.T@(diff-avg)/len(z)
        for reg in [.1,1.,10.]:
            w = np.linalg.solve(A+reg*np.eye(len(A)),B)
            residual = v@w+avg
            yield f'{goal}_{reg}',te+residual
            yield f'{goal}_{reg}_half',te+.5*residual
            yield f'{goal}_{reg}_source',np.c_[te[:,:374],te[:,374:]+residual[:,374:]]


def fold(x,y,long,k,network):
    a = x[:,:2,:374].reshape(-1,374)
    mu,sd = a.mean(0),a.std(0).clip(.01)
    ref = ((a-mu)/sd).clip(-5,5)
    labels = y.repeat(2)
    w = weights(labels,long.repeat(2))
    precision = np.diag(w+2.)
    i = np.arange(len(w))
    precision[i,i^1] = -2.
    coef = coefficients(gram(ref,ref),precision,labels)
    layers = [network[f'p{i}'][5*k:5*(k+1)] for i in range(6)]
    def predict(z):
        d = ((z[:,:374]-mu)/sd).clip(-5,5)
        acoustic = gram(d,ref)@coef[1:]+coef[0]
        u = ((z[:,374:]-network['mu'][k])/network['sigma'][k]).clip(-4,4).astype('f')
        for i in [0,2,4]:
            u = u@layers[i]+layers[i+1]
            if i<4:
                u *= expit(u)
        harmonic = expit(u[:,:,3]).mean(0)
        return 1+3*(acoustic+harmonic)
    return predict


def run():
    torch.set_num_threads(1)
    data,y,long = inputs()
    assert data.shape==(130,43,410)
    start = time.monotonic()
    merged = {}
    for rep in range(10):
        group = np.load(ROOT/f'fusion/{rep}.npz')['group'][::2]
        path = CACHE/f'{rep}.npz'
        if not path.exists():
            h = data[:,:2,374:].reshape(-1,36)
            with TemporaryDirectory(dir=ROOT) as folder:
                dest = Path(folder)/'net.npz'
                fit(h,y.repeat(2),long.repeat(2),masks(group.repeat(2)),'cpu',save=dest)
                with np.load(dest) as raw:
                    net = {k:raw[k] for k in raw.files}
            scores = {}
            for k in range(5):
                tr,te = group!=k,group==k
                predict = fold(data[tr],y[tr],long[tr],k,net)
                for name,z in corrections(data[tr],data[te].reshape(-1,410)):
                    scores.setdefault(name,np.zeros(data.shape[:2]))[te] = predict(z).reshape(te.sum(),-1)
            save(path,**scores)
        with np.load(path) as raw:
            for name in raw.files:
                merged.setdefault(name,np.zeros(data.shape[:2]))[:] += raw[name]*.1
        print(rep+1,round(time.monotonic()-start,1),flush=True)
    with np.load(ROOT/'unseen-scores.npz') as prev,np.load(ROOT/'angle-scores.npz') as angles:
        for name in ['prior','hard']:
            merged[name] = np.c_[prev[name],angles[name][:,15:]]
    np.testing.assert_allclose(merged['unchanged'],merged['prior'],atol=.00005)
    save(ROOT/'restore-scores.npz',**merged)
    evaluate(merged,1+6*y,NAMES_ALL,'restore.csv')
    df = pd.read_csv(ROOT/'restore.csv')
    rows = []
    for key,conditions in [('original',[NAMES[0]]),('medium',[NAMES[1]]),('rooms',EXTRA[:2]),
                           ('reserved',TEST),('angles',ANGLES),('filters',EXTRA[2:])]:
        group = df[df.condition.isin(conditions)].groupby('model')
        summary = group.agg(dict(correct='sum',light='sum',false_light='sum',rare='sum',
                           long='sum',reversed='sum',flips='sum',mae='mean',balanced='mean'))
        rows.append(summary.reset_index().assign(path=key))
    combined = pd.concat(rows,ignore_index=True)
    combined.to_csv(ROOT/'restore-summary.csv',index=False)
    print(combined.pivot(index='model',columns='path',values='correct').to_string())


if __name__=='__main__':
    run()
