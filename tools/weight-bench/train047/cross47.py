"""Follow-up. Cross all 47 neural views and 33 acoustic kernels on matching inner folds."""
import json
import numpy as np
import pandas as pd
from scipy.special import expit
from evaluate47 import (OUT, PANEL, LEVELS, KEEP, R, K, GRADE, BLOCK, Pred,
                        read_models, comparison, references, objective, save)
from panel47 import REPLAY

NN = [(name,s) for name in PANEL if name.startswith('n-') for s in LEVELS]
KK = [(name,s) for name in PANEL if name.startswith('k-') for s in LEVELS]
MODES = ['equal','light-net','light-kernel']
CASES = [str(x) for x in LEVELS]+['any']
WIDTHS = [1,8]


def diverse(loss,case):
    indices = np.arange(len(NN)*len(KK)).reshape(len(NN),len(KK))
    if case!='any':
        i = LEVELS.index(int(case))
        indices = indices[i::4,i::4]
    idx = indices.ravel()
    take = []
    used_n,used_k = set(),set()
    for pos in idx[np.argsort(loss.ravel()[idx],kind='stable')]:
        u,v = divmod(int(pos),len(KK))
        if NN[u][0] not in used_n and KK[v][0] not in used_k:
            take.append((u,v))
            used_n.add(NN[u][0])
            used_k.add(KK[v][0])
            if len(take)==max(WIDTHS):
                return take
    raise AssertionError('Insufficient model diversity')


def channels(data,field):
    def predict(name,s):
        return field(data[name,s,s,0])
    gate = expit((4-.5*(predict('k-a-density',1)+predict('n-h-density',1)))/.35)
    rows = [np.stack([predict(*entry) for entry in choices]) for choices in [NN,KK]]
    return *rows,gate


def combine(n,k,gate,mode):
    if mode=='equal':
        return .5*(n+k)
    g = gate if mode=='light-net' else 1-gate
    return n*g+k*(1-g)


def scores(nn,kk,gate,mode,y):
    # Limit intermediate tensors to a few MiB. No test speakers in this array.
    cost = np.empty((len(nn),len(kk)))
    for i in range(0,len(nn),12):
        p = combine(nn[i:i+12,None],kk[None,:],gate,mode)
        cost[i:i+12] = objective(p,y,GRADE).mean(-1)
    return cost


def run():
    y,long = references()
    data = read_models()
    assert len(NN)==188 and len(KK)==132
    preds,selection,choices = {},{},[]
    for mode in MODES:
        for case in CASES:
            for width in WIDTHS:
                name = f'cross/{mode}/{case}/{width}'
                preds[name] = Pred(np.full((R,len(y),52),np.nan,dtype='f'),None,
                                   np.full(len(REPLAY),np.nan,dtype='f'))
    for b in range(R*K+1):
        r,k = divmod(b,K)
        full = b==R*K
        if full:
            valid = np.ones(len(y),bool)
            def train(q):
                return q.outer[:,:,:2].mean(0,dtype=float).ravel()
            def test(q):
                return q.replay
        else:
            valid = BLOCK[r]!=k
            assert valid.sum()==100
            def train(q):
                return q.inner[r,k,valid].ravel()
            def test(q):
                return q.outer[r,~valid]
        n,m,gate = channels(data,train)
        assert np.isfinite(n).all() and np.isfinite(m).all() and np.isfinite(gate).all()
        tn,tm,tg = channels(data,test)
        for mode in MODES:
            loss = scores(n,m,gate,mode,y[valid].repeat(2))
            assert np.isfinite(loss).all()
            for case in CASES:
                pairs = diverse(loss,case)
                for width in WIDTHS:
                    name = f'cross/{mode}/{case}/{width}'
                    picks = pairs[:width]
                    p = np.mean([combine(tn[i],tm[j],tg,mode) for i,j in picks],axis=0)
                    if full:
                        preds[name].replay[:] = p
                        selection[name] = [[*NN[i],*KK[j]] for i,j in picks]
                    else:
                        preds[name].outer[r,~valid] = p
                        for rank,(i,j) in enumerate(picks):
                            choices.append((name,r,k,rank,*NN[i],*KK[j],loss[i,j]))
        if b%10==0:
            print('Fold',b,'of 50',flush=True)
    records = []
    for name,q in preds.items():
        assert np.isfinite(q.outer).all() and np.isfinite(q.replay).all()
        _,mode,case,width = name.split('/')
        records.append(dict(id=name,mode=mode,ratio=case,width=int(width),**comparison(q,y,long)))
    pd.DataFrame(records).to_csv(OUT/'cross.csv',index=False)
    pd.DataFrame(choices,columns=['id','repeat','fold','rank','net','nr','kernel','kr','cost']).to_csv(
        OUT/'cross-picks.csv',index=False)
    (OUT/'cross.json').write_text(json.dumps(selection,indent=2),encoding='utf-8')
    save(OUT/'cross.npz',names=np.array(list(preds)),y=y,kept=KEEP,long=long,
         pred=np.stack([q.outer.mean(0,dtype=float) for q in preds.values()]),
         replay=np.stack([q.replay for q in preds.values()]),
         by_rep=np.stack([q.outer[:,:,:2] for q in preds.values()]))
    print(len(preds),'selection rules,',len(NN)*len(KK)*len(MODES),'candidate pairs per fold')


if __name__=='__main__':
    run()
