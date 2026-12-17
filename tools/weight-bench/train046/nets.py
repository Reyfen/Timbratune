"""Five independent neural approaches. Batched over folds and seeds, never speakers."""
import argparse
import time
import numpy as np
import torch
from torch.nn import functional as F
from classical import masks,pack,rule
from grid import ROOT,GRID,inputs,folds,save,BANDS

ARCH = dict(small=(32,16),medium=(128,64),large=(320,128,64),
            ordinal=(96,48),residual=(96,48))
NAMES = list(ARCH)
SEEDS = 3


def prepare(x,y,train,target):
    mean = np.array([x[t].mean(0) for t in train])
    sd = np.array([x[t].std(0).clip(.0001) for t in train])
    loc = np.array([y[t].mean() for t in train])[:,None]
    spread = np.array([y[t].std().clip(.00001) for t in train])[:,None]
    affine = np.array([rule(x[t,0],y[t]) for t in train])
    # Ordinal model uses a common five-point latent grid for continuous targets.
    # On listener scores include the exact two broad boundaries.
    if target=='weight':
        cuts = np.tile([2.8,*BANDS,5.2],(len(train),1))
    else:
        cuts = np.array([np.quantile(y[t],[.15,.35,.65,.85]) for t in train])
    return dict(mean=mean,sd=sd,loc=loc,spread=spread,affine=affine,cuts=cuts)


def fit(x,y,train,target,kind,device,seed=46193,steps=40,seeds=SEEDS,extra=None,
        checkpoint=None,objective='default',penalty=.35,inference=None):
    assert (train[:,::2]==train[:,1::2]).all()
    torch.manual_seed(seed)
    spec = prepare(x,y,train,target)
    rows = len(train)*seeds
    tensor = lambda v: torch.as_tensor(v,dtype=torch.float32,device=device)
    repeat = lambda v: tensor(v).repeat_interleave(seeds,dim=0)
    offset = repeat(spec['loc'])
    scale = repeat(spec['spread'])
    yraw = tensor(y)[None]
    val = (yraw-offset)/scale
    cuts = repeat(spec['cuts'])[:,None,:]
    bins = (yraw[...,None]>=cuts).float()
    mask = repeat(train/train.sum(1,keepdims=True))
    def data(a):
        u = np.clip((a[None]-spec['mean'][:,None])/spec['sd'][:,None],-4.,4.)
        base = spec['affine'][:,:1]*a[:,0]+spec['affine'][:,1:]
        return repeat(u),(repeat(base)-offset)/scale
    z,base = data(x)
    ordinal = kind=='ordinal' or objective=='range'
    dims = [x.shape[1],*ARCH[kind],5 if ordinal else (2 if objective=='uncertainty' else 1)]
    params = []
    for a,b in zip(dims,dims[1:]):
        params.extend([(torch.randn(rows,a,b,device=device)*np.sqrt(1.6/a)).requires_grad_(),
                       torch.zeros(rows,1,b,device=device,requires_grad=True)])
    def predict(z,b,training):
        v = z
        for i in range(0,len(params),2):
            rate = .12 if i==0 else (.4 if kind=='large' else .23)
            v = torch.bmm(F.dropout(v,rate,training),params[i])+params[i+1]
            if i+2<len(params):
                v = F.silu(v)
        score = v[:,:,0]+b if kind=='residual' else v[:,:,0]
        return score,v
    opt = torch.optim.AdamW(params,lr=dict(small=.008,large=.0015).get(kind,.0035),
                            weight_decay=.07 if kind=='large' else .03)
    if objective in ('pairs','rare_pairs'):
        # Each pair stays inside its own training fold.
        pairs = np.stack([np.random.default_rng(seed+i).choice(
            np.flatnonzero(t),size=(2,512)) for i,t in enumerate(train)])
        ia,ib = torch.as_tensor(pairs,device=device).repeat_interleave(seeds,0).unbind(1)
    for _ in range(steps):
        p,v = predict(z,base,True)
        loss = F.smooth_l1_loss(p,val,beta=.65,reduction='none')
        if ordinal:
            loss = loss+.85*F.binary_cross_entropy_with_logits(
                v[:,:,1:]+p[...,None]-(cuts-offset[...,None])/scale[...,None],
                bins,reduction='none').mean(2)
        if objective=='uncertainty':
            logvar = v[:,:,1].clamp(-3,3)
            loss += .3*((p-val).square()*torch.exp(-logvar)+logvar)
        if objective=='absolute':
            loss = abs(p-val)
        if objective in ('rare','rare_pairs'):
            loss = loss*(1+1.5*((yraw<3.4)|(yraw>=4.6)))
        diff = (p[:,::2]-p[:,1::2]).square()
        total = (mask*loss).sum()+penalty*(mask[:,::2]*diff).sum()
        if objective in ('pairs','rare_pairs'):
            change = p.gather(1,ia)-p.gather(1,ib)
            target_gap = val.gather(1,ia)-val.gather(1,ib)
            total += .65*(F.softplus(-change*target_gap.sign())*abs(target_gap).clip(0,2)).mean(1).sum()
        opt.zero_grad(set_to_none=True)
        total.backward()
        opt.step()
    with torch.no_grad():
        def estimate(a,b):
            p,v = predict(a,b,False)
            out = (p*scale+offset).reshape(len(train),seeds,-1).cpu().numpy()
            assert np.isfinite(out).all()
            return out
        result = estimate(z,base)
        if inference is not None:
            inference(train,spec,params,seeds)
        if checkpoint is not None:
            save(checkpoint,**spec,kind=kind,**{f'p{i}':p.detach().cpu().numpy()
                                                for i,p in enumerate(params)})
        return result if extra is None else (result,estimate(*data(extra)))


def crossfit(x,y,group,target,kind,device,**kwargs):
    fit_masks = masks(group)
    # Smaller batches bound VRAM for longer corpora and the largest network.
    batch = (5 if kind=='large' else 10) if len(y)>1300 else (8 if len(y)>700 else 15)
    out = []
    for i in range(0,len(fit_masks),batch):
        out.extend(fit(x,y,fit_masks[i:i+batch],target,kind,device,
                       seed=46193+i,**kwargs))
    values = np.array(out)
    return pack(values.mean(1),group),pack(values.std(1),group)


def setup():
    torch.set_num_threads(2)
    if torch.cuda.is_available():
        torch.cuda.set_per_process_memory_fraction(.49)
        return 'cuda'
    return 'cpu'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--targets',nargs='+',default=['weight','impression','breath','size','contact'])
    parser.add_argument('--start',type=int,default=0)
    parser.add_argument('--stop',type=int)
    args = parser.parse_args()
    device = setup()
    print(device,'3 seeds 40 epochs',flush=True)
    start = time.monotonic()
    for target in args.targets:
        x,y = inputs(target)
        group = folds(target).repeat(2)
        for i in range(args.start,args.stop or len(GRID[target])):
            dest = ROOT/'nets'/target/f'{i}.npz'
            if dest.exists():
                continue
            z = x[:,:,i].reshape(len(group),-1).astype(float)
            result = {}
            for kind in NAMES:
                result[kind],result[kind+'_sd'] = crossfit(z,y.repeat(2),group,target,kind,device)
            save(dest,**result)
            if i%10==0 or i==1:
                print(target,i,'elapsed',round(time.monotonic()-start,1),flush=True)
        print(target,'complete',round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    main()
