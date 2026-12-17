"""0.4.2 experiment. All sequence reductions ignore padding, including partial tails."""
import torch
from torch import nn
import torch.nn.functional as F

STAGES=('channel','reliability','perceptual','independent','fusion','student')


def moments(x,weights):
    w=weights[...,None]
    denom=w.sum(-2).clamp_min(.0001)
    mu=(x*w).sum(-2)/denom
    var=(x.square()*w).sum(-2)/denom-mu.square()
    return torch.cat([mu,(var.clamp_min(0)+1e-5).sqrt()],-1)


def dense(dims,dropout):
    layers=[]
    for a,b in zip(dims[:-2],dims[1:-1]):
        layers.extend([nn.Linear(a,b),nn.LayerNorm(b),nn.SiLU(),nn.Dropout(dropout)])
    return nn.Sequential(*layers,nn.Linear(*dims[-2:]))


class Channel(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=dense([160,192,128,80],.1)

    def forward(self,m,mask):
        return self.net(moments(m,mask))


class Reliability(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=nn.Sequential(nn.Conv1d(80,64,5,padding=2),nn.SiLU(),
                               nn.Conv1d(64,32,3,padding=1),nn.SiLU())
        self.quality=nn.Conv1d(32,1,1)
        self.drift=dense([64+22,48,1],.1)

    def forward(self,m,mask,aux):
        h=self.net(m.transpose(1,2))
        local=self.quality(h).squeeze(1)
        global_logit=self.drift(torch.cat([moments(h.transpose(1,2),mask),aux],-1))
        return local,global_logit


class Perceptual(nn.Module):
    def __init__(self):
        super().__init__()
        self.net=dense([375,192,64,6],.3)

    def forward(self,v):
        return self.net(v)


class Temporal(nn.Module):
    def __init__(self,widths,hidden,dropout):
        super().__init__()
        self.blocks=nn.ModuleList()
        c=80
        for i,k in enumerate(widths):
            d=2**i
            self.blocks.append(nn.Sequential(nn.Conv1d(c,k,5,padding=2*d,dilation=d),
                                             nn.SiLU(),nn.Dropout(dropout)))
            c=k
        self.attend=nn.Linear(c,1)
        self.out=dense([c*2,hidden,6],dropout)

    def forward(self,m,mask,_aux,parent,_cam):
        n=len(_cam)  # Only the record count is used. This path reads Mel data alone.
        h=m.transpose(1,2)
        for block in self.blocks:
            h=block(h)*mask[:,None,:]
        h=h.transpose(1,2)
        gate=torch.sigmoid(self.attend(h))*mask[:,:,None]
        # Sum over every window of each recording. Short windows have less mass.
        z=torch.cat([(gate*h).sum(1),(gate*h.square()).sum(1),gate.sum(1)],-1)
        v=z.new_zeros(n,z.size(1)).index_add_(0,parent,z)
        mu,sq=(v[:,:-1]/v[:,-1:].clamp_min(.0001)).chunk(2,dim=-1)
        return self.out(torch.cat([mu,((sq-mu.square()).clamp_min(0)+1e-5).sqrt()],-1))


def network(name):
    if name=='channel':
        return Channel()
    if name=='reliability':
        return Reliability()
    if name=='perceptual':
        return Perceptual()
    if name=='independent':
        return Temporal([128,160,192,192],128,.18)
    if name=='fusion':
        return dense([12+22+1,48,16,6],.2)
    if name=='student':
        return Temporal([32,40,48],40,.1)
    raise ValueError(name)


def value(logits):
    return logits[:,5].sigmoid()


def weighted_loss(logits,y,spread,weight,pairs,cost,thresholds,temperature,penalty,teacher=None):
    # Provisional ordinal proxy based on normalized thickness, with soft boundaries.
    p=(logits[:,:5]).log_softmax(-1)
    cum=((y[:,None]-thresholds)/(temperature+.35*spread[:,None])).sigmoid()
    target=torch.cat([1-cum[:,:1],cum[:,:-1]-cum[:,1:],cum[:,-1:]],-1)
    pred=value(logits)
    expected_error=((target@cost)*p.exp()).sum(1)
    loss=-(target*p).sum(1)+penalty*expected_error+4*F.smooth_l1_loss(pred,y,beta=.09,reduction='none')
    if teacher is not None:
        soft=(teacher[:,:5]/2).softmax(-1)
        mimic=4*F.kl_div((logits[:,:5]/2).log_softmax(-1),soft,reduction='none').sum(1)
        loss=.65*loss+.35*(mimic+5*(pred-value(teacher)).square())
    i,j=pairs
    gap=y[i]-y[j]
    # Give near-ties little influence. All pairs here share a singer and mic path.
    rank=F.softplus(-10*(pred[i]-pred[j])*gap.sign())*gap.abs().clamp(max=.25)
    return (loss*weight).sum()/weight.sum().clamp_min(.001)+3*rank.sum()/max(1,len(i))


def fuse_features(tab,p,q):
    # Both branches are frozen. Bound extreme logits before the small combiner.
    return torch.cat([p.clamp(-6,6),q.clamp(-6,6),tab[:,160:183]],-1)


def pooled_inputs(channel,reliability,mel,mask,aux,parent,cam):
    delta=channel(mel,mask)
    local,drift=reliability(mel,mask,aux)
    quality=(.1+.9*local.sigmoid())*(.1+.9*drift.sigmoid())*mask
    choice=quality.sum(-1,keepdim=True)
    spec=moments(mel+delta[:,None,:],quality)
    inputs=torch.cat([spec,aux,drift.sigmoid()],-1)
    merged=inputs.new_zeros(len(cam),184).index_add_(0,parent,torch.cat([inputs*choice,choice],-1))
    return torch.cat([merged[:,:-1]/merged[:,-1:].clamp_min(.0001),cam],-1)
