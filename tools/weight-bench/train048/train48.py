"""Train only on the 125 eligible speakers. Evaluate matched outer folds and independent audio."""
from argparse import ArgumentParser
import numpy as np
from panel47 import inputs, KEEP, ALL, IX, REPLAY, REMOVED, ROOT, R, K, save
from inner48 import DIR
from stack48 import NAMES
from gates48 import design,fit,predict,MAIN
from evaluate47 import BLOCK, Pred, comparison
from replay47 import Replay


def rows(raw,p,idx,seconds):
    path = idx.ravel()
    assert p.shape==idx.shape+(3,)
    x = design(p.reshape(-1,3),raw['a'][path],raw['s'][path],np.broadcast_to(seconds,idx.shape).ravel())
    return x.reshape(*idx.shape,25)


def training(raw,stack):
    x,y,index = [],[],[]
    for b in range(R*K):
        r,k = divmod(b,K)
        use = BLOCK[r]!=k
        tr = KEEP[use]
        p = stack['inner'][r,k,use]
        x.append(rows(raw,p,IX[tr,:2],raw['seconds'][tr,None]))
        y.append(raw['y'][tr])
        index.append(tr)
    return np.stack(x),np.stack(y),np.stack(index)


def at(params,j):
    return {key:v[j] for key,v in params.items()}


def full(raw,stack,device):
    # The final gate trains on the held-out candidate estimates, never the predictions of in-sample fits.
    p = stack['outer'][:,:,:2].mean(0,dtype=float)
    x = rows(raw,p,IX[KEEP,:2],raw['seconds'][KEEP,None])
    params = at(fit(x[None],p[None],raw['y'][KEEP][None],device),0)
    save(DIR/'gate.npz',**params)
    return params


def external(raw,stack,params):
    from matrix46 import DEST
    import pandas as pd
    seconds = pd.read_csv(DEST/'readings.csv').query('path==0').seconds.to_numpy()
    with np.load(ROOT/'vvd/trials.npz') as v:
        t = np.r_[seconds[REMOVED].repeat(52),v['seconds']]
    x = rows(raw,stack['replay'],REPLAY,t)
    p,w = predict(x,params)
    save(DIR/'external.npz',context=x,methods=list(p),scores=np.stack(list(p.values())),
         weights=np.stack(list(w.values())))
    return p


def local_files():
    with np.load(DIR/'private.npz') as f:
        engine = Replay(f['a'],f['h'],f['s'])
        values = np.stack([engine.predict(k) for k in NAMES],axis=-1)
        x = design(values,f['a'],f['s'],f['seconds'])
    with np.load(DIR/'gate.npz') as f:
        p,w = predict(x,dict(f))
    save(DIR/'local.npz',context=x,methods=list(p),scores=np.stack(list(p.values())),
         weights=np.stack(list(w.values())))


def run(device):
    import pandas as pd
    import torch
    torch.set_num_threads(1)
    raw = inputs(True)
    with np.load(DIR/'stack.npz') as f:
        stack = dict(f)
    np.testing.assert_array_equal(stack['blocks'],BLOCK)
    np.testing.assert_array_equal(stack['y'],raw['y'][KEEP])
    x,y,tr = training(raw,stack)
    print('Training',x.shape,device,flush=True)
    params = fit(x,x[...,:3],y,device)
    save(DIR/'gate-folds.npz',train=tr,**params)
    final = full(raw,stack,device)
    ext = external(raw,stack,final)
    pred = np.full((len(ext),R,len(KEEP),52),np.nan,dtype='f')
    weights = np.full(pred.shape+(3,),np.nan,dtype='f')
    for b in range(R*K):
        r,k = divmod(b,K)
        hold = BLOCK[r]==k
        test = KEEP[hold]
        assert not np.isin(test,tr[b]).any()
        z = rows(raw,stack['outer'][r,hold],ALL[test],raw['seconds'][test,None])
        q,w = predict(z.reshape(-1,25),at(params,b))
        assert list(q)==list(ext)
        pred[:,r][:,hold] = np.stack(list(q.values())).reshape(len(q),len(test),52)
        weights[:,r][:,hold] = np.stack(list(w.values())).reshape(len(q),len(test),52,3)
    assert np.isfinite(pred).all() and np.isfinite(weights).all()
    np.testing.assert_allclose(pred[:3].transpose(1,2,3,0),stack['outer'],atol=2.e-6)
    save(DIR/'scores.npz',outer=pred,weights=weights,methods=list(ext),train=tr)
    records = []
    for i,key in enumerate(ext):
        p = Pred(pred[i],None,ext[key])
        row = comparison(p,stack['y'],stack['long'])
        z = weights[i,:,:,:2]
        row.update(id=key,split=z[...,0].mean(),focus=z[...,1].mean(),even=z[...,2].mean(),
                   change=(z[:,:,0].argmax(-1)!=z[:,:,1].argmax(-1)).mean(),
                   shift=abs(z[:,:,0]-z[:,:,1]).sum(-1).mean()*.5,
                   hard_calls=(z.max(-1)>.75).mean())
        records.append(row)
    df = pd.DataFrame(records).set_index('id')
    df.to_csv(DIR/'metrics.csv')
    print(df.sort_values('cost')[['cost','mae','big','light_mae','long_mae','mic_gap']].head(8).round(5))
    print(len(df),'gating rules. Primary cost',df.loc[MAIN,'cost'],flush=True)


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('--device',default='cuda')
    parser.add_argument('--local-only',action='store_true')
    args = parser.parse_args()
    if args.local_only:
        local_files()
    else:
        run(args.device)
