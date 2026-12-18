"""Small, audio-only gating models. The same saved parameters run without Torch at inference."""
import numpy as np
from scipy.special import softmax,expit
from scipy.spatial.distance import cdist
from panel47 import objective,factors

GRADE = (3,3,0)
MAIN = 'neural-quality'
VIEWS = ['scores','quality','acoustic']
WIDTHS = dict(scores=6,quality=14,acoustic=25)
NN_SEEDS = 7


def families(view):
    extra = ['unpaired','stable','stable-linear'] if view=='quality' else []
    return ['linear','neural','residual']+extra


def design(p,a,s,seconds):
    """Features from the current file only. No vote, speaker identity or reference mic."""
    y = np.asarray(p,float)
    first,second,third = y.T
    duration = np.log1p(np.minimum(20,np.asarray(seconds,float)))
    return np.c_[y,abs(first-second),abs(second-third),abs(third-first),
                 duration,s[:,[11,18,20,23]],s[:,[50,57,59]]-s[:,[26,33,35]],
                 a[:,0],s[:,[2,4,5,6,9,10,14,16,19,22]]]


def torch_fit(x,p,y,kind,device):
    import torch
    from net47 import terms
    # Fit independent model copies for each outer block and seed. No batch normalization.
    g,n,_,d = x.shape
    seeds = NN_SEEDS if not kind.endswith('linear') else 1
    torch.manual_seed(48001)
    def ts(a):
        return torch.as_tensor(np.asarray(a),dtype=torch.float32,device=device)
    u = ts(x.reshape(g,1,n*2,d))
    m = ts(p.reshape(g,1,n*2,3))
    target = ts(y.repeat(2,axis=1)[:,None])
    direction = ts(factors(y,GRADE).repeat(2,axis=1)[:,None])
    def rand(*shape):
        return torch.randn(*shape,dtype=torch.float32,device=device)
    def layer(q,b,scale):
        return [v.requires_grad_() for v in [scale*rand(g,seeds,q,b)/np.sqrt(q),
                                             torch.zeros(g,seeds,1,b,device=device)]]
    if kind.endswith('linear'):
        params = layer(d,3,0.)
    else:
        params = layer(d,12,1.)+layer(12,1 if kind=='residual' else 3,.15)
    opt = torch.optim.AdamW(params,lr=.025,weight_decay=.02)
    for _ in range(65):
        z = u@params[0]+params[1]
        if len(params)==4:
            z = torch.tanh(z)@params[2]+params[3]
        if kind=='residual':
            change = .25*torch.tanh(z[...,0])
            pred = m.mean(-1)+change
            reg = .65*change.square().mean(-1)
        else:
            w = torch.softmax(z,-1)
            pred = (m*w).sum(-1)
            reg = .04*((w-1/3)**2).sum(-1).mean(-1)
            if kind!='unpaired':
                strength = 1.2 if kind.startswith('stable') else .045
                reg = reg+strength*(w[...,::2,:]-w[...,1::2,:]).square().sum(-1).mean(-1)
        loss = terms(pred,target,direction).mean(-1)+reg
        if kind!='unpaired':
            loss = loss+.16*(pred[...,::2]-pred[...,1::2]).square().mean(-1)
        opt.zero_grad(set_to_none=True)
        loss.sum().backward()
        opt.step()
    return [v.detach().cpu().numpy() for v in params]


def fit(x,p,y,device='cpu'):
    """x[g,n,2,25], p[g,n,2,3], y[g,n]. Each row of g is an independent fit."""
    g,n = y.shape
    assert x.shape==(g,n,2,25) and p.shape==(g,n,2,3)
    assert np.isfinite(x).all() and np.isfinite(p).all() and np.isfinite(y).all()
    mu,sd = x.mean((1,2)),x.std((1,2)).clip(.02)
    params = dict(mu=mu,sd=sd)
    grid = np.array([(i,j,20-i-j) for i in range(21) for j in range(21-i)])/20.
    # A single constant mixture chosen solely on training examples.
    params['constant'] = np.stack([grid[objective(t@grid.T,v[:,None,None],GRADE).mean((0,1)).argmin()]
                                   for t,v in zip(p,y)])
    scores = objective(p,y[:,:,None,None],GRADE)
    centered = scores-scores.mean(-1,keepdims=True)
    z = ((x-mu[:,None,None])/sd[:,None,None]).clip(-3,3)
    for view in VIEWS:
        d = WIDTHS[view]
        h = z[...,:d]
        design = np.concatenate([np.ones((g,n,2,1)),h],axis=-1).reshape(g,n*2,-1)
        tr = design.transpose(0,2,1)
        ridge = 60*np.eye(d+1)
        ridge[0,0] = 4
        params['ridge-'+view] = np.linalg.solve(tr@design+ridge,tr@centered.reshape(g,n*2,3))
        # One vote per neighbor. Average its two channel costs and features.
        params['near-'+view] = h.mean(2)
        for kind in families(view):
            for j,mat in enumerate(torch_fit(h,p,y,kind,device)):
                params[f'{kind}-{view}-{j}'] = mat
    params['loss'] = centered.mean(2)
    return params


def infer(x,params):
    """Return candidate weights and additive correction for each strategy."""
    n = len(x)
    assert x.shape==(n,25) and np.isfinite(x).all()
    scores = x[:,:3]
    z = ((x-params['mu'])/params['sd']).clip(-3,3)
    w = {}
    delta = {}
    for key,v in zip(['split','focus','even','all','split+focus','split+even','focus+even'],
                     [[1,0,0],[0,1,0],[0,0,1],[1,1,1],[1,1,0],[1,0,1],[0,1,1]]):
        w[key] = np.broadcast_to(np.array(v)/sum(v),(n,3))
    eye = np.eye(3)
    w['median'] = eye[np.argsort(scores,axis=1)[:,1]]
    w['constant'] = np.broadcast_to(params['constant'],(n,3))
    duration = expit((np.expm1(x[:,6])-10)/2)
    w['duration'] = (1-duration[:,None])*w['all']+duration[:,None]*w['even']
    for view in VIEWS:
        u = z[:,:WIDTHS[view]]
        score = np.c_[np.ones(n),u]@params['ridge-'+view]
        w['ridge-'+view] = softmax(-score/.10,axis=-1)
        # One distance per training speaker. Chunk the matrix to cap peak memory.
        means = []
        for i in range(0,n,512):
            d = cdist(u[i:i+512],params['near-'+view],metric='sqeuclidean')
            ids = np.argpartition(d,14,axis=1)[:,:15]
            means.append(params['loss'][ids].mean(1))
        w['near-'+view] = softmax(-np.vstack(means)/.10,axis=1)
        for kind in families(view):
            key = kind+'-'+view
            v = u@params[key+'-0']+params[key+'-1']
            if not kind.endswith('linear'):
                v = np.tanh(v)@params[key+'-2']+params[key+'-3']
            if kind=='residual':
                delta[key] = .25*np.tanh(v[...,0]).mean(0)
                w[key] = w['all']
            else:
                w[key] = softmax(v,axis=-1).mean(0)
        for kind in ['neural','ridge','near','linear']:
            key = kind+'-'+view
            w['hard-'+key] = eye[w[key].argmax(1)]
    # Keep a duration prior and let the audio adjust it by at most half the mixture.
    for family in ['linear','neural','stable']:
        w['time-'+family] = .5*(w['duration']+w[family+'-quality'])
    for key,weights in w.items():
        assert np.isfinite(weights).all() and weights.min()>=0 and np.allclose(weights.sum(1),1)
    return w,delta


def predict(x,params):
    w,d = infer(x,params)
    p = {k:((x[:,:3]*q).sum(1)+d.get(k,0.)).clip(1,7) for k,q in w.items()}
    return p,w
