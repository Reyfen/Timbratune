"""Discourage channel-induced shifts in the breathiness score. Never fit a singer's data."""
import numpy as np
import pandas as pd
from grid import ROOT,inputs,folds
from assess import metrics
from vowels46 import load,check

PENALTIES = [0,.5,2,8,32,128]


def estimate(train,y,test):
    raw = train.reshape(2*len(y),-1)
    mu,s = raw.mean(0),raw.std(0).clip(.01)
    x = (raw-mu)/s
    q = (test-mu)/s
    shift = x[::2]-x[1::2]
    base = x.T@x/len(x)+np.eye(x.shape[1])
    cost = shift.T@shift/len(shift)
    b = x.T@(y-y.mean()).repeat(2)/len(x)
    w = np.stack([np.linalg.solve(base+alpha*cost,b) for alpha in PENALTIES])
    return q@w.T+y.mean()


def main():
    meta,src = load()
    x,y = inputs('breath')
    z = src['breath']
    group = folds('breath')
    assert len(z)==2*len(meta) and x.shape[2:]==z.shape[1:]
    out = np.zeros((len(y)*2,len(PENALTIES)))
    transfer = np.zeros((len(z),len(PENALTIES)))
    for j in range(x.shape[2]):
        u = x[:,:,j].astype(float)
        for k in range(5):
            tr = group!=k
            out[(~tr).repeat(2)] += estimate(u[tr],y[tr],u[~tr].reshape(-1,u.shape[-1]))/x.shape[2]
        transfer += estimate(u,y,z[:,j])/x.shape[2]
    speech = metrics(out.T.reshape(len(PENALTIES),-1,2),y,'breath')
    speech['penalty'] = PENALTIES
    speech.to_csv(ROOT/'air-speech.csv',index=False)
    print(speech.round(3).to_string(index=False))
    scores = {'paired_'+str(a):transfer[:,i] for i,a in enumerate(PENALTIES)}
    scores['fixed045'] = src['dsp'][:,3]
    table = check(meta,src,scores,'air-singers.csv')
    print(table.pivot(index=['path','subset'],columns='method',values='correct').to_string())


if __name__=='__main__':
    main()
