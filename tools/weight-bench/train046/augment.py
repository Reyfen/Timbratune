"""On all 288 weight treatments, test whether an auxiliary kernel helps the prior blend."""
import time
import numpy as np
import pandas as pd
from common import speech,kernel,ridge,weights
from grid import ROOT,inputs,save
from assess import loss,metrics
from classical import masks,pack

AMOUNTS = [.10,.35]
DIR = ROOT/'augment'


def generate():
    x,y = inputs('weight')
    views = x.reshape(260,288,-1).transpose(1,0,2).astype(float)
    f,q,_,long,_ = speech()
    np.testing.assert_allclose(1+6*q,y)
    start = time.monotonic()
    for rep in range(10):
        dest = DIR/f'{rep}.npz'
        if dest.exists():
            continue
        with np.load(ROOT/f'fusion/{rep}.npz') as raw:
            g = raw['group']
            harmonics = raw['harmonics']
            ref = raw['044']
        full = []
        for mask in masks(g):
            tr = np.flatnonzero(mask)
            te = np.flatnonzero(~mask)
            w = weights(q[tr//2],long[tr//2])
            K = sum(kernel(f[k],tr) for k in ['aux','mel','cam'])/3
            def estimate(A):
                score = np.zeros(260)
                score[te] = ridge(A,tr,te,y[tr//2],w)[:,0]
                return score
            values = [estimate(K)]
            for view in views:
                B = kernel(view,tr)
                values.extend(estimate((1-amount)*K+amount*B) for amount in AMOUNTS)
            full.append(values)
        block = np.stack([pack(v,g) for v in np.stack(full).transpose(1,0,2)])
        preds = .5*(block+harmonics)
        np.testing.assert_allclose(preds[0],ref,atol=.00005)
        save(dest,preds=preds)
        print(rep,round(time.monotonic()-start,1),flush=True)


def evaluate():
    x,y = inputs('weight')
    scores = {}
    choices = []
    for rep in range(10):
        raw = np.load(DIR/f'{rep}.npz')['preds'].reshape(-1,6,130,2)
        g = np.load(ROOT/f'fusion/{rep}.npz')['group'][::2]
        for k in range(5):
            tr,te = (g!=k),(g==k)
            v = raw[:,k+1][:,tr]
            assert np.isfinite(v).all() and np.isnan(raw[:,k+1][:,te]).all()
            out = raw[:,0][:,te]
            def record(key,value):
                scores.setdefault(key,np.zeros((130,2)))[te] += value/10
            record('044_cpu',out[0])
            z = out[1:].reshape(4,72,len(AMOUNTS),-1,2)
            for i,amount in enumerate(AMOUNTS):
                record(f'all_{amount}',z[:,:,i].mean((0,1)))
                for j,name in enumerate(['original','flatten','shift','fixed']):
                    record(f'{name}_{amount}',z[j,:,i].mean(0))
            risks = dict(ranges=loss(v,y[tr],'weight'),absolute=abs(v-y[tr][None,:,None]).mean((1,2)))
            for key,err in risks.items():
                order = np.argsort(err)
                record(key+'_first',out[order[0]])
                record(key+'_25',out[order[:25]].mean(0))
                # With marginal evidence of improvement, retain the previous reading.
                record(key+'_buffer',out[order[0]] if err[0]-err.min()>.025 else out[0])
                for j,b in enumerate(order[:25]):
                    choices.append(dict(rep=rep,fold=k,risk=key,position=j,config=(b-1)//len(AMOUNTS),
                                        amount=AMOUNTS[(b-1)%len(AMOUNTS)] if b else 0))
    result = metrics(np.stack(list(scores.values())),y,'weight')
    result.insert(0,'method',list(scores))
    result.to_csv(ROOT/'augment.csv',index=False)
    save(ROOT/'augment.npz',**scores)
    pd.DataFrame(choices).to_csv(ROOT/'augment-choices.csv',index=False)
    print(result[['method','o_correct','s_correct','o_rare','s_rare','o_mae','s_mae',
                  'o_light','s_light','o_false_light','s_false_light']].round(3).to_string(index=False))


if __name__=='__main__':
    generate()
    evaluate()
