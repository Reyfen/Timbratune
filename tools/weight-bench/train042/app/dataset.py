"""Input validation, fold isolation, training-only scaling and recording batches."""
import numpy as np
import torch


def read(path):
    with np.load(path,allow_pickle=False) as f:
        d={k:f[k] for k in f.files}
    n=len(d['y'])
    assert n==556 and all(np.isfinite(v).all() for v in d.values())
    assert d['cam'].shape==(n,192)
    assert d['mel'].shape==(int(d['count'].sum()),96,80)
    assert d['aux'].shape==(len(d['mel']),22)
    assert (d['first']==np.cumsum(d['count'])-d['count']).all()
    assert (d['length']>=1).all() and (d['length']<=96).all()
    assert np.array_equal(d['source']==2,d['fold']==-1)
    assert np.bincount(d['source']).tolist()==[264,260,32]
    assert set(d['fold'])=={-1,0,1,2,3,4}
    assert (d['y'][:524]>=0).all() and (d['y'][:524]<=1).all() and (d['y'][524:]==-1).all()
    assert all(len(set(d['fold'][d['person']==p]))==1 for p in set(d['person']))
    assert (d['device'][:524].reshape(-1,2)==[0,1]).all()
    assert (d['device'][524:].reshape(-1,4)==[0,1,2,3]).all()
    for k in ['source','person','take','y','count','seconds']:
        assert np.array_equal(d[k][:524:2],d[k][1:524:2]),k
    return d


def split(d,k):
    val=(k+1)%5
    fold=d['fold']
    parts=[np.flatnonzero(m) for m in ((fold>=0)&(fold!=k)&(fold!=val),fold==val,fold==k,fold<0)]
    groups=[set(d['person'][p]) for p in parts]
    assert sum(map(len,groups))==len(set.union(*groups)) and all(groups)
    return parts


def window_ids(d,records):
    return np.concatenate([np.arange(d['first'][r],d['first'][r]+d['count'][r]) for r in records])


def scales(d,train):
    w=window_ids(d,train)
    good=np.arange(96)<d['length'][w,None]
    return {k:(v.mean(0),v.std(0).clip(.01)) for k,v in (
        ('mel',d['mel'][w][good].astype('f')),('aux',d['aux'][w]),('cam',d['cam'][train]))}


class Store:
    def __init__(self,d,stats,device):
        self.d=d
        self.device=device
        for k,(mu,std) in stats.items():
            val=((d[k].astype('f')-mu)/std).clip(-6,6)
            setattr(self,k,torch.as_tensor(val,device=device))
        for k in ('spread','y','seconds'):
            setattr(self,k,torch.as_tensor(d[k],device=device))
        self.mask=torch.as_tensor(np.arange(96)<d['length'][:,None],device=device,dtype=torch.float32)
        self.mel*=self.mask[...,None]
        # Each corrupted window has a corresponding source window. These labels
        # are used only during auxiliary training and validation.
        self.ref=np.arange(len(self.mask))
        for i in np.flatnonzero((d['source']<2)&(d['device']==1)):
            a,b=window_ids(d,[i]),window_ids(d,[i-1])
            assert np.array_equal(d['length'][a],d['length'][b])
            self.ref[a]=b
        raw=d['aux'][:,8]  # 0.4.0 median corrected H1*-A3* in that window
        self.good=torch.as_tensor(np.exp(-np.abs(raw-raw[self.ref])/4),device=device)
        self.ref=self.indices(self.ref)

    def indices(self,a):
        return torch.as_tensor(a,device=self.device,dtype=torch.long)

    def window_batch(self,ids):
        w=self.indices(ids)
        return self.mel[w],self.mask[w],self.aux[w],self.mel[self.ref[w]],self.good[w]

    def record_batch(self,r):
        w=self.indices(window_ids(self.d,r))
        parent=self.indices(np.repeat(np.arange(len(r)),self.d['count'][r]))
        ix=self.indices(r)
        return self.mel[w],self.mask[w],self.aux[w],parent,self.cam[ix]

    def labels(self,r):
        ix=self.indices(r)
        sub=self.d
        same=sub['person'][r,None]==sub['person'][r]
        same&=sub['device'][r,None]==sub['device'][r]
        i,j=np.where(np.triu(same,1))
        weight=(1-.6*self.spread[ix])*torch.where(self.seconds[ix]>=10,1.,.35)
        return self.y[ix],self.spread[ix],weight,(self.indices(i),self.indices(j))


def batches(d,records,window,batch_size,seed):
    # Keep a singer's six songs on one input together for the ranking term.
    rng=np.random.default_rng(seed)
    if window:
        ids=window_ids(d,records)
        if seed is not None:
            rng.shuffle(ids)
        return [ids[i:i+batch_size] for i in range(0,len(ids),batch_size)]
    groups={}
    for i in records:
        key=(d['person'][i],d['device'][i])
        groups.setdefault(key,[]).append(i)
    groups=list(groups.values())
    if seed is not None:
        rng.shuffle(groups)
    out=[]
    buf=[]
    for group in groups:
        if buf and len(buf)+len(group)>batch_size:
            out.append(np.asarray(buf))
            buf=[]
        buf.extend(group)
    if buf:
        out.append(np.asarray(buf))
    return out
