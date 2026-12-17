"""One multiclass classifier vs three independently fitted evidence models."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.special import softmax,expit
from sklearn.linear_model import LogisticRegression
import torch
from torch.nn import functional as F
from common import BANDS, speech
from data45 import ROOT,PREV,load,rules
from probability import temperature,intervals,BINS,CUTS

SEEDS = 4


def predict(x,y,train,device,separate):
    torch.manual_seed(45217)
    mu = np.array([x[t].mean(0) for t in train])
    sd = np.array([x[t].std(0).clip(.01) for t in train])
    z = ((x[None]-mu[:,None])/sd[:,None]).clip(-4,4)
    copies = 3 if separate else 1
    n = len(train)*SEEDS*copies
    tensor = lambda v:torch.as_tensor(v,dtype=torch.float32,device=device)
    mask = tensor(train).repeat_interleave(SEEDS*copies,dim=0)
    data = tensor(z).repeat_interleave(SEEDS*copies,dim=0)
    t = tensor(np.eye(3)[y])
    desired = t.T.repeat(len(train)*SEEDS,1) if separate else t[None]
    pars = []
    for a,b in [(x.shape[1],64),(64,32),(32,1 if separate else 3)]:
        pars += [(torch.randn(n,a,b,device=device)/np.sqrt(a)).requires_grad_(),
                 torch.zeros((n,1,b),device=device,requires_grad=True)]
    def forward(training):
        v = data
        for i in [0,2,4]:
            v = torch.bmm(F.dropout(v,.25,training),pars[i])+pars[i+1]
            if i<4:
                v = F.silu(v)
        return v
    optimizer = torch.optim.AdamW(pars,lr=.004,weight_decay=.04)
    for _ in range(32):
        v = forward(True)
        if separate:
            objective = F.binary_cross_entropy_with_logits(v[:,:,0],desired,reduction='none')
        else:
            objective = -(v.log_softmax(2)*desired).sum(2)
        loss = ((mask*objective).sum(1)/mask.sum(1)).sum()
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
    with torch.no_grad():
        raw = forward(False).cpu().numpy()
    if separate:
        raw = raw.reshape(len(train),SEEDS,3,len(y)).transpose(0,1,3,2)
    return raw.reshape(len(train),SEEDS,len(y),3).mean(1)


def experiment(x,label,groups,device):
    subsets = [(k,) for k in range(5)]+list(combinations(range(5),2))
    predictions = {}
    for group in groups:
        train = np.array([~np.isin(group,s) for s in subsets])
        assert (train[:,::2]==train[:,1::2]).all()
        for separate in [True,False]:
            out = predict(x,label,train,device,separate)
            for k in range(5):
                tr,te = group!=k,group==k
                inner = np.zeros((len(label),3))
                for j in range(5):
                    if j==k:
                        continue
                    idx = subsets.index(tuple(sorted((k,j))))
                    assert not train[idx,te|(group==j)].any()
                    inner[group==j] = out[idx,group==j]
                if separate:
                    q = np.zeros((te.sum(),3))
                    for j in range(3):
                        platt = LogisticRegression(C=1.).fit(inner[tr,j,None],label[tr]==j)
                        q[:,j] = platt.predict_proba(out[k,te,j,None])[:,1]
                    values = {'independent':expit(out[k,te]),'independent_scaled':q}
                else:
                    t = temperature(inner[tr],label[tr])
                    values = {'one':softmax(out[k,te],axis=1),'one_scaled':softmax(out[k,te]/t,axis=1)}
                for name,p in values.items():
                    predictions.setdefault(name,np.zeros((len(label),3)))[te] += p/p.sum(1,keepdims=True)
    return {k:v/len(groups) for k,v in predictions.items()}


def main():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(2)
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.25)
    m,x,targets,groups = load()
    label = np.digitize((targets[:260,0]-1)/6,BANDS)
    f = speech()[0]
    preds = {}
    for name in ['reduced','source']:
        for kind,p in experiment(f[name],label,groups[:,:260],device).items():
            preds[name+'_'+kind] = p
        print(device,name,flush=True)
    with np.load(PREV/'repeated.npz') as data:
        base = np.digitize(data['blend_reduced'],BANDS)
    with np.load(PREV/'repeated-probabilities.npz') as data:
        preds['044'] = data['blend_reduced']
    s = rules(x)[:260:2,1]
    rare = ((s>=np.median(s))&(label[::2]==0)) | ((s<np.median(s))&(label[::2]==2))
    assert rare.sum()==11
    records,bins = [],[]
    for name,p in preds.items():
        assert np.isfinite(p).all() and (p>=0).all() and np.allclose(p.sum(1),1)
        for mic in range(2):
            q,y,choice = p[mic::2],label[mic::2],base[mic::2]
            hit = choice==y
            score = q[np.arange(len(y)),choice]
            group = np.digitize(score,CUTS)
            ece = 0.
            for j,band in enumerate(BINS):
                use = group==j
                n = use.sum()
                if not n:
                    continue
                count = hit[use].sum()
                lo,hi = intervals(count,n)
                ece += abs(score[use].sum()-count)/len(y)
                bins.append(dict(method=name,mic=mic,band=band,n=n,right=count,
                                 mean=score[use].mean(),observed=count/n,lo=lo,hi=hi))
            keep = score>=.8
            records.append(dict(method=name,mic=mic,own_correct=(q.argmax(1)==y).sum(),
                                brier=((q-np.eye(3)[y])**2).sum(1).mean(),
                                ece=ece,above80=keep.sum(),correct=hit[keep].sum(),
                                above90=(score>=.9).sum(),right90=hit[score>=.9].sum(),
                                rare_alerts=(keep&rare).sum(),rare_wrong=(keep&rare&~hit).sum(),
                                rare_conf=score[rare].mean()))
    table = pd.DataFrame(records)
    print(table.round(3).to_string(index=False))
    table.to_csv(ROOT/'confidence.csv',index=False)
    pd.DataFrame(bins).to_csv(ROOT/'confidence-bins.csv',index=False)
    np.savez(ROOT/'confidence.npz',**preds)


if __name__=='__main__':
    main()
