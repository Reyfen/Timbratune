"""Independent and shared networks on the same recordings, with masked supervision."""
import argparse
import time
import numpy as np
import torch
from torch.nn import functional as F
from data45 import ROOT,TARGETS,BLOCKS,FOCUS,load,inputs,summary

SEEDS = 3
SHAPES = {'solo':(160,64),'focus':(160,64),'shared':(160,64),'wide':(496,216)}
REPS = 10


def batch(x,y,train,device,widths,seed,save=None):
    """Fit independent models per mask and seed. Never share statistics between folds."""
    torch.manual_seed(seed)
    n = len(train)
    nout = y.shape[1]
    make = lambda z: torch.as_tensor(z,device=device,dtype=torch.float32)
    xs = np.asarray(x,dtype=np.float32)
    active = np.isfinite(y).any(1)
    assert np.array_equal(active[::2],active[1::2])
    fit = train & active[None,:]
    scale = np.stack([xs[v].std(0).clip(1.e-4) for v in fit])
    mean = np.stack([xs[v].mean(0) for v in fit])
    typ = np.stack([np.nanmean(y[v],axis=0) for v in fit])
    spread = np.stack([np.nanstd(y[v],axis=0).clip(1.e-6) for v in fit])
    ok = np.isfinite(y[active])[None,:,:] & fit[:,active,None]
    assert (ok.sum(1)>0).all() and np.array_equal(ok[:,::2],ok[:,1::2])
    repeat = lambda z: make(z).repeat_interleave(SEEDS,dim=0)
    mask = repeat(ok/ok.sum(1,keepdims=True))
    target = repeat(np.where(ok,(y[active][None]-typ[:,None])/spread[:,None],0.))
    def standardize(a):
        return repeat(((a[None]-mean[:,None])/scale[:,None]).clip(-4.,4.))
    feats = standardize(xs[active])
    params = []
    dims = [x.shape[1],*widths,nout]
    for i,(a,b) in enumerate(zip(dims,dims[1:])):
        p = torch.randn((n*SEEDS,a,b),device=device)*(1./np.sqrt(a))
        params.extend([p.requires_grad_(),torch.zeros(n*SEEDS,1,b,device=device,requires_grad=True)])
    def predict(z,training):
        for j in (0,2,4):
            z = torch.bmm(F.dropout(z,.12 if j==0 else .30,training),params[j])+params[j+1]
            if j<4:
                z = F.silu(z)
        return z
    optimizer = torch.optim.AdamW(params,lr=.003 if widths[0]<400 else .0016,weight_decay=.03)
    for step in range(40):
        v = predict(feats,True)
        score = F.smooth_l1_loss(v,target,beta=.7,reduction='none')
        same = (v[:,::2]-v[:,1::2]).square()
        loss = (score*mask).sum()+.7*(same*mask[:,::2]).sum()
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
    with torch.no_grad():
        result = predict(standardize(xs),False).cpu().numpy().reshape(n,SEEDS,len(xs),nout)
    if save is not None:
        assert n==1 and train.all()
        np.savez(ROOT/(save+'.npz'),mean=mean,scale=scale,typ=typ,spread=spread,
                 **{f'param{j}':p.detach().cpu().numpy() for j,p in enumerate(params)})
    result = result.mean(1)*spread[:,None]+typ[:,None]
    assert np.isfinite(result).all()
    return result


def estimate(arr,y,train,name,device,seed,save=False):
    if name in ('shared','wide'):
        return batch(inputs(arr,BLOCKS),y,train,device,SHAPES[name],seed,name if save else None)
    all_scores = []
    for j,key in enumerate(TARGETS):
        selected = FOCUS[key] if name=='focus' else BLOCKS
        label = f'{name}-{key}' if save else None
        pred = batch(inputs(arr,selected),y[:,j:j+1],train,device,SHAPES[name],seed+j,label)
        all_scores.append(pred)
    return np.concatenate(all_scores,axis=2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('modes',nargs='*',default=list(SHAPES))
    args = parser.parse_args()
    torch.set_num_threads(3)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.50)
    start = time.monotonic()
    m,x,y,groups = load()
    print(device,len(m),'recordings',len(groups),'partitions',flush=True)
    for name in args.modes:
        assert name in SHAPES
        rows = []
        for r,group in enumerate(groups):
            train = group[None,:]!=np.arange(5)[:,None]
            scores = estimate(x,y,train,name,device,45012+309*r)
            rows.append(scores[group,np.arange(len(y))])
            print(name,r+1,'elapsed',round(time.monotonic()-start,1),flush=True)
        np.save(ROOT/(name+'-splits.npy'),np.asarray(rows))
        estimate(x,y,np.ones((1,len(y)),bool),name,device,45012,save=True)
        summary(y,m,{name:np.mean(rows,0)},name+'-result')
    predictions = {name:np.load(ROOT/(name+'-splits.npy')).mean(0) for name in SHAPES
                   if (ROOT/(name+'-splits.npy')).is_file()}
    summary(y,m,predictions,'networks')


if __name__=='__main__':
    main()
