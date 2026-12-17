"""Sequence baselines with only within-clip windows. Keep the paired microphone paths together."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import time
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.nn import functional as F
from grid import ROOT,TARGETS,inputs,folds,save
from assess import metrics

ARCHS = ['cnn','tcn','gru','attention','transformer']
WINDOWS = [1,3,5,10,20,50,100,300]


class Sequence(nn.Module):
    def __init__(self,n,mode):
        super().__init__()
        self.mode = mode
        self.embed = nn.Sequential(nn.Linear(n,32),nn.LayerNorm(32),nn.SiLU(),nn.Dropout(.18))
        if mode in ('cnn','tcn'):
            self.layers = nn.ModuleList([
                nn.Sequential(nn.Conv1d(32,32,3,padding=d,dilation=d),nn.SiLU(),nn.Dropout(.15))
                for d in ([1,1] if mode=='cnn' else [1,2,4,8])])
        if mode=='gru':
            self.rnn = nn.GRU(32,16,batch_first=True,bidirectional=True)
        if mode=='transformer':
            self.pos = nn.Parameter(.01*torch.randn(1,300,32))
            self.enc = nn.TransformerEncoderLayer(32,4,64,.18,batch_first=True)
        self.importance = nn.Linear(32,1)
        self.head = nn.Sequential(nn.Linear(64,24),nn.SiLU(),nn.Dropout(.25),nn.Linear(24,1))

    def forward(self,x):
        valid = x[:,:,-1]>0
        z = self.embed(x[:,:,:-1])*valid[:,:,None]
        if self.mode in ('cnn','tcn'):
            for layer in self.layers:
                z = (z+layer(z.transpose(1,2)).transpose(1,2))*valid[:,:,None]
        if self.mode=='gru':
            z,_ = self.rnn(z)
        if self.mode=='transformer':
            z = self.enc(z+self.pos[:,:z.shape[1]],src_key_padding_mask=~valid)
        logits = self.importance(z).squeeze(-1) if self.mode!='cnn' else torch.zeros_like(valid,dtype=z.dtype)
        weight = torch.softmax(logits.masked_fill(~valid,-1.e6),1)[:,:,None]
        avg = (weight*z).sum(1)
        sd = ((weight*(z-avg[:,None]).square()).sum(1)+1.e-6).sqrt()
        return self.head(torch.cat([avg,sd],1))[:,0]


def windows(x,length):
    # Begin at first voiced bin. Trim trailing silence in the batch.
    mask = x[:,:,-1]>0
    start = mask.argmax(1)
    assert mask.any(1).all()
    width = min(length,int((x.shape[1]-mask[:,::-1].argmax(1)-start).max()))
    ix = start[:,None]+np.arange(width)
    return x[np.arange(len(x))[:,None],ix.clip(0,x.shape[1]-1)]*(ix<x.shape[1])[:,:,None]


def train(x,y,group,target,mode,seed,length,steps=32):
    prediction = np.zeros((len(y),len(WINDOWS)))
    for k in range(5):
        torch.manual_seed(seed+100*k)
        tr,te = group!=k,group==k
        assert np.array_equal(tr[::2],tr[1::2])
        good = x[tr][x[tr,:,-1]>0][:,:-1].astype(float)
        z = x.copy()
        z[:,:,:-1] = ((x[:,:,:-1]-good.mean(0))/good.std(0).clip(.01)).clip(-4,4)
        z[:,:,:-1] *= z[:,:,-1:]
        values = torch.tensor(windows(z[tr],length),dtype=torch.float32)
        mu,sd = y[tr].mean(),y[tr].std()
        labels = torch.tensor((y[tr]-mu)/sd,dtype=torch.float32)
        ratio = torch.ones_like(labels)
        if target=='weight':
            ratio += ((y[tr]<3.4)|(y[tr]>=4.6)).astype('float32')*1.5
        model = Sequence(x.shape[-1]-1,mode)
        opt = torch.optim.AdamW(model.parameters(),lr=.0025,weight_decay=.03)
        for _ in range(steps):
            # Paired mini-batches. Keep group balance and clip lengths fixed.
            for ids in torch.randperm(len(labels)//2).split(96):
                ids = (ids[:,None]*2+torch.arange(2)).flatten()
                p = model(values[ids])
                loss = (F.smooth_l1_loss(p,labels[ids],reduction='none')*ratio[ids]).mean()
                loss += .2*(p[::2]-p[1::2]).square().mean()
                opt.zero_grad(set_to_none=True)
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(),2.)
                opt.step()
        model.eval()
        with torch.no_grad():
            for j,t in enumerate(WINDOWS):
                v = torch.tensor(windows(z[te],t),dtype=torch.float32)
                prediction[te,j] = torch.cat([model(b) for b in v.split(64)]).numpy()*sd+mu
    assert np.isfinite(prediction).all()
    return prediction.reshape(-1,2,len(WINDOWS))


_CACHE = {}


def worker(job):
    key,mode,length,rep = job
    torch.set_num_threads(1)
    dest = ROOT/'temporal'/f'{key}-{mode}-{length}-{rep}.npz'
    if not dest.exists():
        if key not in _CACHE:
            _CACHE.clear()
            _CACHE[key] = inputs(key,True)
        x,y = _CACHE[key]
        p = train(x.reshape(-1,*x.shape[2:]),y.repeat(2),folds(key,rep).repeat(2),
                  key,mode,46137+rep,length)
        save(dest,p=p)
    return job


def report(schedule):
    rows = []
    for key,mode,length in dict.fromkeys(j[:3] for j in schedule):
        p = np.mean([np.load(ROOT/'temporal'/f'{key}-{mode}-{length}-{rep}.npz')['p']
                     for k,m,l,rep in schedule if (key,mode,length)==(k,m,l)],0)
        from grid import population
        values = metrics(p.transpose(2,0,1),population(key)[key].values,key)
        rows.append(values.assign(target=key,method=mode,trained_bins=length,test_bins=WINDOWS))
    pd.concat(rows,ignore_index=True).to_csv(ROOT/'temporal.csv',index=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--reps',type=int,default=3)
    parser.add_argument('--workers',type=int,default=3)
    args = parser.parse_args()
    start = time.monotonic()
    work = [(k,m,l,r) for k in TARGETS for l in (WINDOWS[::-1] if k=='weight' else [300])
            for m in ARCHS for r in range(args.reps)]
    with ProcessPoolExecutor(args.workers) as pool:
        for i,k in enumerate(pool.map(worker,work),1):
            print(k,i,len(work),round(time.monotonic()-start,1),flush=True)
    report(work)
