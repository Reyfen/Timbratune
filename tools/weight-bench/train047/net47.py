"""Grouped, independent neural fits. Shared initial draws and dropout across penalty choices."""
import numpy as np
import torch
from torch.nn import functional as F
from panel47 import Outputs,weight,factors,UNIT,IX

CONTROLS = dict(pitch=[25,26,27],tract=[25,29,30],both=[25,26,27,29,30],mic=[0,1,4,5])


def terms(p,y,direction):
    e = p-y
    d = (e.abs()-.125).relu()
    m = d.clamp_max(.5)
    return (1+torch.sign(e)*direction)*(2*m*(d-.5*m)+.04*d.square())/UNIT


def fit(x,base,items,settings,rule,steps,seeds,device,seed,aux,amount,size):
    g = len(items)
    def ts(v):
        return torch.as_tensor(np.asarray(v),device=device,dtype=torch.float32)
    people = np.stack([job[5] for job in items])
    train = np.stack([job[6] for job in items])
    target = base['y'][people]
    assert np.isfinite(target).all()
    weights = ts([[weight(y,base['seconds'][p],rule,key[2]) for y,p in zip(target,people)]
                  for key in settings]).repeat_interleave(2,-1)[:,:,None,:]
    direction = ts([factors(target,key) for key in settings]).repeat_interleave(2,-1)[:,:,None,:]
    teacher = ts(target.repeat(2,axis=1))[None,:,None,:]
    u = x[train]
    mu,sd = u.mean(1,keepdims=True),u.std(1,keepdims=True).clip(.01)
    def scaled(v):
        return ts(((v-mu)/sd).clip(-4,4))[None,:,None,:,:]
    data = scaled(u)
    torch.manual_seed(seed)
    par = []
    layers = [x.shape[1],size,size//2,1]
    for a,b in zip(layers,layers[1:]):
        p = torch.randn((1,g,seeds,a,b),device=device)*(1./np.sqrt(a))
        bias = torch.zeros((1,g,seeds,1,b),device=device)
        par.extend([v.repeat(len(settings),1,1,1,1).requires_grad_() for v in [p,bias]])
    optim = torch.optim.AdamW(par,lr=.009,weight_decay=.04)
    def forward(data,drop):
        v = data
        for i in [0,2,4]:
            if drop:
                prob = .2 if i else .1
                mask = torch.rand((1,g,seeds,*v.shape[3:]),device=device)>=prob
                v = v*mask/(1-prob)
            v = v@par[i]+par[i+1]
            if i<4:
                v = F.silu(v)
        return 1+6*v[...,0].sigmoid()
    if aux:
        controls = IX[people][:,:,CONTROLS[aux]].reshape(g,-1)
        context = scaled(x[controls])
    for step in range(steps):
        p = forward(data,True)
        cost = (weights*terms(p,teacher,direction)).mean(-1)
        cost += .14*(p[...,::2]-p[...,1::2]).square().mean(-1)
        if aux:
            v = forward(context,False).reshape(*p.shape[:-1],people.shape[1],-1)
            cost += amount*(v[...,1:]-v[...,:1]).square().mean((-1,-2))
        optim.zero_grad(set_to_none=True)
        cost.sum().backward()
        optim.step()
    lengths = [len(job[-1]) for job in items]
    preds = np.empty((len(settings),g,max(lengths)),dtype='f')
    # Prediction chunks keep the large feature sets and full holdout sheets within 6 GB.
    with torch.no_grad():
        for start in range(0,max(lengths),256):
            width = min(max(lengths)-start,256)
            te = np.empty((g,width),int)
            for j,job in enumerate(items):
                part = job[-1][start:start+width]
                te[j] = train[j,0]
                te[j,:len(part)] = part
            preds[:,:,start:start+width] = forward(scaled(x[te]),False).mean(2).cpu().numpy()
    snap = {}
    if items[0][1]<0:
        params = [v.detach().cpu().numpy() for v in par]
        for j,job in enumerate(items):
            pre = str(job[4])+'_'
            snap[pre+'mean'] = mu[j,0]
            snap[pre+'sd'] = sd[j,0]
            snap.update({pre+'p'+str(i):p[:,j] for i,p in enumerate(params)})
    return [preds[:,j,:length] for j,length in enumerate(lengths)],snap


def run(x,base,items,settings,rule,device,aux=None,amount=0.,size=32,steps=48,seeds=5):
    out = Outputs(settings)
    params = {}
    # Training jobs of equal width have identical tensor shapes and disjoint parameters.
    batch = min(24,max(2,int(120/(len(settings)*max(1,x.shape[1]/120)*(2 if aux else 1)))))
    count = 0
    for n in [75,100,125]:
        current = [job for job in items if len(job[5])==n]
        for j in range(0,len(current),batch):
            block = current[j:j+batch]
            pred,snap = fit(x,base,block,settings,rule,steps,seeds,device,470100+count,aux,amount,size)
            for job,p in zip(block,pred):
                out.put(job,p)
            params.update(snap)
            count += len(block)
    assert count==len(items)
    return out,params
