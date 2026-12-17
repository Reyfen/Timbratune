"""Differences in song ratings, evaluated only on unseen people and titles."""
import time
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score
from grid import ROOT,OUT,save
from accuracy import design
from paired import schedule


def contrasts(x,tr,te,y):
    # All differences and all weight estimates are antisymmetric by construction.
    a = x[:,tr].reshape(len(x),-1,x.shape[-1])
    scale = np.sqrt((a*a).mean(1,keepdims=True)).clip(.001)
    a = (a/scale).clip(-4,4)
    h = (x[:,te].reshape(len(x),-1,x.shape[-1])/scale).clip(-4,4)
    b = y[tr].repeat(2)
    d = a[:,::2]-a[:,1::2]
    at = a.transpose(0,2,1)
    mat = at@a+2*d.transpose(0,2,1)@d+len(b)*np.eye(a.shape[2])
    w = np.linalg.solve(mat,(at@b)[...,None])
    return (h@w).reshape(len(x),-1,2)


def main():
    pairs = design()
    y = pairs.gap.values
    a = 2*(6*pairs.person+pairs.song1-1).to_numpy()
    b = 2*(6*pairs.person+pairs.song2-1).to_numpy()
    x = np.stack([np.load(ROOT/f'songs/{i}.npz')['weight'] for i in range(1,7)])
    assert x.shape[:3]==(6,44,288)
    X = x.reshape(6,22,2,288,-1).transpose(1,0,2,3,4).reshape(264,288,-1)
    gap = np.stack([X[a+j]-X[b+j] for j in (0,1)],axis=1).transpose(2,0,1,3)
    gap = gap.astype(float)
    start = time.monotonic()
    predictions = np.zeros((288,len(y),2))
    support = np.zeros(len(y))
    for j,(tr,te) in enumerate(schedule(pairs)):
        predictions[:,te] += contrasts(gap,tr,te,y)
        support[te] += 1
        if j%50==0:
            print(j,round(time.monotonic()-start,1),flush=True)
    assert (support==3).all()
    predictions /= 3.
    previous = np.load(OUT/'weight044/paired.npz')
    rolled = predictions.reshape(4,4,3,3,2,len(y),2)
    values = {k:previous[k] for k in ['032','041','043','richer','recheck']}
    views = {k:z for k,z in zip(['original','flatten','shift','fixed'],rolled.mean((1,2,3,4)))}
    views.update({f'tract{i}':z for i,z in enumerate(rolled.mean((0,2,3,4)))})
    views['average'] = predictions.mean(0)
    # No individual treatment picked after observing scores on these songs.
    for name,p in views.items():
        values[name] = p
        values[name+'_blend'] = .75*values['043']+.25*p
    valid = abs(y)>1.e-6
    large = abs(y)>=1
    oppose = large & (y*pairs.st.values>0)
    rows,certainty = [],[]
    for name,p in values.items():
        for j in range(2):
            hit = p[:,j]*y>0
            rows.append(dict(method=name,mic=j,correct=hit[valid].sum(),reversed=(~hit[large]).sum(),
                             opposed=hit[oppose].sum(),mae=abs(p[:,j]-y).mean() if name!='032' else np.nan))
    for j in range(2):
        baseline = values['043'][:,j]
        hit = baseline*y>0
        agree = (predictions[:,:,j]*baseline>0).mean(0)
        confidence = {'gap':abs(baseline),'agreement':agree,
                      'direction_gap':abs(baseline)*agree,
                      'spread':-predictions[:,:,j].std(0)}
        for key,c in confidence.items():
            top = np.argsort(-np.where(valid,c,-np.inf))[:81]
            certainty.append(dict(method=key,mic=j,auc=roc_auc_score(hit[valid],c[valid]),
                                  top81=hit[top].sum(),large=large[top].sum(),
                                  large_right=(hit[top]&large[top]).sum()))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/'relative.csv',index=False)
    pd.DataFrame(certainty).to_csv(ROOT/'relative-confidence.csv',index=False)
    save(ROOT/'relative.npz',all_configs=predictions,**values)
    print(result.pivot(index='method',columns='mic',values=['correct','reversed','opposed']).to_string())


if __name__=='__main__':
    main()
