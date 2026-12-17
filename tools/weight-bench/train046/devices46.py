"""Private optional transfer audit. Only channel agreement and intended relative contrasts."""
from itertools import combinations
import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from channels import measure
from common import kernel,ridge,weights
from networks import fit
from room_fit import ARMS,inputs
from grid import OUT,ROOT,BANDS
from pack_data import TT,DEVICES

DIR = ROOT/'private-check'


def extract():
    DIR.mkdir(exist_ok=True,parents=True)
    records = []
    for i,take in enumerate(TT):
        dest = DIR/f'{i}.npz'
        if not dest.exists():
            waves = [np.memmap(OUT/'inputs'/f'{take}_{mic}.pcm','<f8','r') for mic in DEVICES]
            measure(dest,str(i),DEVICES,waves)
        with np.load(dest) as raw:
            assert list(raw['conditions'])==DEVICES
            records.append({k:raw[k] for k in ['v032','v040','x','reduced']})
    return {k:np.vstack([v[k] for v in records]) for k in records[0]}


def predict(data,y,long,extra):
    scores = {'032':extra['v032'],'040':extra['v040']}
    for arm,cols in dict(ARMS,measured=[10,11]).items():
        h = data['reduced'][:,cols].reshape(-1,36)
        z = np.vstack([data['x'][:,cols].reshape(-1,374),extra['x']])
        train,test = np.arange(len(h)),np.arange(len(h),len(z))
        labels = y.repeat(len(cols))
        length = long.repeat(len(cols))
        w = weights(labels,length)
        gram = sum(kernel(x,train) for x in [z[:,:22],z[:,22:182],z[:,182:]])/3
        a = ridge(gram,train,test,labels,w,1.5*len(cols)/2)[:,0]
        _,b = fit(h,labels,length,np.ones((1,len(h)),bool),'cpu',extra=extra['reduced'])
        scores[arm] = 1+3*(a+b[0])
    for mode in ['synthetic','measured']:
        arms = ['prior','band','room']
        paths = [0,1,4,5,6,7,8]
        labels = [0,0,0,0,0,1,2]
        if mode=='measured':
            arms += ['measured']
            paths += [10,11]
            labels += [3,3]
        x = np.concatenate([data['x'],data['reduced']],axis=2)[:,paths]
        classes = np.tile(labels,len(x))
        model = make_pipeline(StandardScaler(),LogisticRegression(C=.025,max_iter=400,class_weight='balanced'))
        model.fit(x.reshape(-1,x.shape[-1]),classes)
        p = model.predict_proba(np.column_stack([extra['x'],extra['reduced']]))
        values = np.column_stack([scores[k] for k in arms])
        scores[mode+'_soft'] = (values*p).sum(1)
        scores[mode+'_hard'] = values[np.arange(len(values)),p.argmax(1)]
        print('Route counts',mode,np.bincount(p.argmax(1),minlength=len(arms)))
    return scores


def summarize(scores):
    rows = []
    assert len(TT)==8 and len(DEVICES)==4
    for name,p in scores.items():
        z = p.reshape(8,4)
        legacy = name in ('032','040')
        labels = np.digitize(z,[10.,12.5] if legacy else BANDS)
        if legacy:
            labels[(z<0)|(z>=20)|~np.isfinite(z)] = -1
        repeated = np.stack([labels[:,a]==labels[:,b] for a,b in combinations(range(4),2)])
        relative = z[4:6,None,:,None]-z[None,:4,None,:]
        same = np.eye(4,dtype=bool)
        rows.append(dict(method=name,agreement=repeated.sum(),all_four=(np.ptp(labels,1)==0).sum(),
                         invalid=(labels<0).sum(),light_preferred=(labels[:2]==0).sum(),
                         light_all=(labels[:4]==0).sum(),heavy=(labels[4:6]==2).sum(),
                         intended_same=(relative[:,:,same]>0).sum(),intended_switch=(relative[:,:,~same]>0).sum(),
                         spread=np.ptp(z,axis=1).mean() if not legacy else np.nan))
    df = pd.DataFrame(rows)
    df.to_csv(ROOT/'devices-summary.csv',index=False)
    print(df.round(3).to_string(index=False))


if __name__=='__main__':
    torch.set_num_threads(1)
    summarize(predict(*inputs(),extract()))
