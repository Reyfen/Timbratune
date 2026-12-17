"""Small independent multilayer networks trained in parallel, one row per model."""
from itertools import combinations
import numpy as np
from scipy.special import softmax
import torch
from torch.nn import functional as F
from common import ROOT, BANDS, speech, weights, report

SINGLE = [(k,) for k in range(5)]
PAIRS = list(combinations(range(5),2))
SEEDS = 5


def fit(x,y,long,train,device,seeds=SEEDS,steps=48,extra=None,shifts=None,penalty=0.,save=None):
    # No batch normalization, no shared weights, no averaging across training sets.
    # Masked-out audio never contributes to a loss, feature transform or gradient.
    torch.manual_seed(44179)
    def tensor(z):
        return torch.as_tensor(z,device=device,dtype=torch.float32)
    n = len(train)
    if x.ndim==2:
        x = np.broadcast_to(x,(n,*x.shape))
    mu = np.array([a[t].mean(0) for a,t in zip(x,train)])
    sigma = np.array([a[t].std(0).clip(.01) for a,t in zip(x,train)])
    data = tensor(((x-mu[:,None])/sigma[:,None]).clip(-4,4)).repeat_interleave(seeds,dim=0)
    mask = tensor(train).repeat_interleave(seeds,dim=0)
    reg = np.zeros_like(train,dtype=float)
    for k,t in enumerate(train):
        reg[k,t] = weights(y[t],long[t])
    w = tensor(reg).repeat_interleave(seeds,dim=0)
    y3 = tensor(np.eye(3)[np.digitize(y,BANDS)])[None]
    target = tensor(y)[None]
    size = n*seeds
    params = []
    for a,b in [(data.shape[-1],32),(32,16),(16,4)]:
        matrix = torch.randn((size,a,b),device=device)*(1./np.sqrt(a))
        bias = torch.zeros((size,1,b),device=device)
        params.extend([matrix.requires_grad_(),bias.requires_grad_()])
    optimizer = torch.optim.AdamW(params,lr=.009,weight_decay=.04)
    def scaled(a):
        return tensor(((a[None,:,:]-mu[:,None])/sigma[:,None]).clip(-4,4)).repeat_interleave(seeds,dim=0)
    if shifts is not None:
        assert len(shifts)*2 == len(y) and shifts.shape[1]==5
        intervention = scaled(shifts.reshape(-1,shifts.shape[-1]))
    def forward(training,v=data):
        for i in [0,2,4]:
            v = torch.bmm(F.dropout(v,.20 if i else .10,training),params[i])+params[i+1]
            if i<4:
                v = F.silu(v)
        return v
    for _ in range(steps):
        z = forward(True)
        score = z[:,:,3].sigmoid()
        ce = -(z[:,:,:3].log_softmax(-1)*y3).sum(2)
        delta = F.smooth_l1_loss(score,target.expand_as(score),beta=.07,reduction='none')
        pairs = (score[:,::2]-score[:,1::2]).square()
        loss = ((mask*ce + 6*w*delta).sum(1) + 10*(pairs*mask[:,::2]).sum(1))/mask.sum(1)
        if shifts is not None and penalty:
            changes = forward(False,intervention)[:,:,3].sigmoid().reshape(size,-1,5)
            cost = (changes[:,:,1:]-changes[:,:,:1]).square().mean(2)
            loss += penalty*(cost*mask[:,::2]).sum(1)/mask[:,::2].sum(1)
        optimizer.zero_grad(set_to_none=True)
        loss.sum().backward()
        optimizer.step()
    with torch.no_grad():
        raw = forward(False).cpu().numpy().reshape(n,seeds,len(y),4)
        if save is not None:
            np.savez(save,mu=mu,sigma=sigma,**{'p'+str(i):p.cpu().numpy() for i,p in enumerate(params)})
        if extra is not None:
            aux = forward(False,scaled(extra))[:,:,3].sigmoid().cpu().numpy()
            return raw,aux.reshape(n,seeds,len(extra)).mean(1)
    assert np.isfinite(raw).all()
    return raw


def select(raw,folds,groups):
    # Outer scores and inner calibration scores indexed by the outer holdout.
    full = np.full((len(folds),4),np.nan)
    inner = np.full((5,len(folds),4),np.nan)
    for j,key in enumerate(groups):
        z = raw[j].mean(0)
        z[:,3] = torch.tensor(raw[j,:,:,3]).sigmoid().mean(0).numpy()
        if len(key)==1:
            test = folds==key[0]
            full[test] = z[test]
        else:
            a,b = key
            inner[a,folds==b] = z[folds==b]
            inner[b,folds==a] = z[folds==a]
    assert np.isfinite(full).all()
    if PAIRS[0] in groups:
        assert np.array_equal(np.isfinite(inner[:,:,0]),folds[None,:]!=np.arange(5)[:,None])
    return full,inner


def main():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(2)
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.25)
    f,y,g,long,folds = speech()
    group = folds.repeat(2)
    f['ps_source'] = np.c_[f['ps'],f['source']]
    f['ps_reduced'] = np.c_[f['ps'],f['reduced']]
    f['ps_half'] = np.c_[f['ps'],f['half']]
    f['human_GPS'] = np.c_[f['ps'],g.repeat(2)]
    f['human_GPS_source'] = np.c_[f['human_GPS'],f['source']]
    f['combined'] = np.c_[f['acoustic'],f['source']]
    f['filtered_flat'] = np.c_[f['source'],f['flat_cam']]
    f['hybrid_flat'] = np.c_[f['combined'],f['flat_cam']]
    f['no_f0'] = np.c_[f['source'],f['cam']]
    for mode in ('original','flat','fixed'):
        f[mode+'_GPS'] = np.stack([np.c_[f['ps'],np.load(ROOT/f'g-{mode}-{k}.npy')] for k in range(5)])
        f[mode+'_GPS_source'] = np.stack([np.c_[gps,f['source']] for gps in f[mode+'_GPS']])
    out = ROOT/'nets'
    out.mkdir(exist_ok=True)
    preds = {}
    names = ('raw','smooth','partial','reduced','detail','source','half','acoustic','combined',
             'original_cam','vocoder_cam','flat_cam','fixed_cam','filtered_flat','hybrid_flat','no_f0',
             'ps','ps_source','ps_reduced','ps_half','human_GPS','human_GPS_source','original_GPS','original_GPS_source',
             'flat_GPS','flat_GPS_source','fixed_GPS','fixed_GPS_source')
    for name in names:
        x = f[name]
        # GPS arrays depend on the outer training set. They are diagnostic only.
        groups = SINGLE+PAIRS if x.ndim==2 else SINGLE
        train = np.array([~np.isin(group,key) for key in groups])
        assert (train[:,::2]==train[:,1::2]).all()
        raw = fit(x,y.repeat(2),long.repeat(2),train,device)
        full,inner = select(raw,group,groups)
        np.savez(out/(name+'.npz'),full=full,inner=inner)
        preds[name] = full[:,3].copy()
        print(device,name,'three-way classifier correct',
              (softmax(full[:,:3],axis=1).argmax(1)==np.digitize(y.repeat(2),BANDS)).reshape(-1,2).sum(0),flush=True)
    report('neural',preds,y,long)


if __name__=='__main__':
    main()
