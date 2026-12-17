"""Learn which views to combine per utterance. Hold all versions of a speaker together."""
from itertools import combinations
import time
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.nn import functional as F
from common import speech
from assess import metrics
from grid import BANDS,ROOT,PRIOR,save,inputs,definition
from opposed import indicators

KINDS = ['mean','attention','acoustic','joint','correction','correction_pairs']
DIR = ROOT/'sets'


class Views(nn.Module):
    def __init__(self,kind,config,global_size,prior_size):
        super().__init__()
        self.kind = kind
        self.register_buffer('config',config)
        self.use_views = kind!='acoustic'
        self.global_branch = kind in ['joint','acoustic']
        self.correct = kind.startswith('correction')
        n = 0
        if self.use_views:
            self.local = nn.Sequential(nn.Linear(57+config.shape[1],48),nn.SiLU(),
                                       nn.Linear(48,24),nn.SiLU())
            if kind!='mean':
                self.selector = nn.Linear(24,2)
            n += 48
        if self.global_branch:
            self.global_model = nn.Sequential(nn.Dropout(.2),nn.Linear(global_size,64),nn.SiLU(),
                                              nn.Dropout(.25),nn.Linear(64,32),nn.SiLU())
            n += 32
        if self.correct:
            n += prior_size
        self.final = nn.Sequential(nn.Dropout(.20),nn.Linear(n,32),nn.SiLU(),nn.Dropout(.20),nn.Linear(32,1))

    def forward(self,x,z,prior,base):
        parts = []
        if self.use_views:
            if self.training:
                # A fresh quarter of the grid per update. All views are used in evaluation.
                ids = torch.randperm(x.shape[1],device=x.device)[:72]
                x = x[:,ids]
                config = self.config[ids]
            else:
                config = self.config
            h = self.local(torch.cat([x,config.expand(len(x),-1,-1)],2))
            if self.kind=='mean':
                parts.extend([h.mean(1),h.std(1)])
            else:
                q = torch.softmax(self.selector(h),1)
                parts.append(torch.bmm(q.transpose(1,2),h).flatten(1))
        if self.global_branch:
            parts.append(self.global_model(z))
        if self.correct:
            parts.append(prior)
        v = self.final(torch.cat(parts,1)).squeeze(1)
        return base+.8*v if self.correct else 4+v


def experts(rep,fold):
    with np.load(ROOT/f'fusion/{rep}.npz') as raw,np.load(ROOT/f'gates/{rep}.npz') as gates:
        g = raw['group']
        test = g==fold
        # The auxiliary experts used for training held out both the scored
        # speaker and the current outer test fold. The latter supplies no stats.
        def get(x):
            assert np.isnan(x[fold+1,test]).all()
            return np.where(test,x[0],x[fold+1])
        fields = [get(raw[k]) for k in ['044','043','harmonics','multi','zero_pitch','flat']]
        fields += [get(gates[k]) for k in ['contrast_either','contrast_both','acoustic_all']]
    return np.column_stack(fields),test


def experiment(device):
    x,y = inputs('weight')
    f,_,_,long,_ = speech()
    cfg = pd.get_dummies(definition('weight').astype(str),dtype=float).values
    tensor = lambda u:torch.as_tensor(u,dtype=torch.float32,device=device)
    x = x.reshape(260,288,-1)
    assert x.shape[-1]==57 and np.isfinite(x).all()
    z = np.c_[f['acoustic'],f['reduced'],f['detail']]
    cfg = tensor(cfg)
    time0 = time.monotonic()
    for rep in range(10):
        for k in range(5):
            path = DIR/f'{rep}-{k}.npz'
            if path.exists():
                continue
            p,te = experts(rep,k)
            tr = ~te
            assert np.array_equal(tr[::2],tr[1::2])
            def standardize(a):
                return tensor(((a-a[tr].mean(0))/a[tr].std(0).clip(.01)).clip(-4,4))
            allrows = [standardize(x),standardize(z),standardize(p),tensor(p[:,0])]
            train = [a[tr] for a in allrows]
            test = [a[te] for a in allrows]
            label = tensor(y.repeat(2)[tr])
            w = ((label<3.4)|(label>=4.6)).float()*1.25+1
            w *= tensor(np.where(long.repeat(2)[tr],1.,.8))
            w /= w.mean()
            target = torch.stack([label>=3.4,label>=4.6],1).float()
            cuts = tensor(BANDS)
            diff = label[:,None]-label[None,:]
            mask = (diff.abs()>=1).float()
            outputs = {'ref':p[te,0]}
            for kind in KINDS:
                scores = []
                for r in range(3):
                    torch.manual_seed(46800+rep*100+10*k+r)
                    model = Views(kind,cfg,z.shape[1],p.shape[1]).to(device)
                    opt = torch.optim.AdamW(model.parameters(),lr=.004,weight_decay=.06)
                    for step in range(50):
                        if step==35:
                            opt.param_groups[0]['lr'] = .001
                        v = model(*train)
                        err = F.smooth_l1_loss(v,label,beta=.55,reduction='none')
                        ordinal = F.binary_cross_entropy_with_logits(
                            (v[:,None]-cuts)/.35,target,reduction='none').mean(1)
                        loss = ((err+.28*ordinal)*w).mean()+.22*(v[::2]-v[1::2]).square().mean()
                        if kind=='correction_pairs':
                            margins = (v[:,None]-v[None,:])*diff.sign()
                            loss += .45*(F.softplus(.7-margins)*mask).sum()/mask.sum()
                        opt.zero_grad(set_to_none=True)
                        loss.backward()
                        nn.utils.clip_grad_norm_(model.parameters(),2.)
                        opt.step()
                    model.eval()
                    with torch.inference_mode():
                        scores.append(model(*test).cpu().numpy())
                outputs[kind] = np.mean(scores,0)
                assert np.isfinite(outputs[kind]).all()
            save(path,te=te,**outputs)
            print(rep,k,round(time.monotonic()-time0,1),flush=True)


def evaluate():
    _,y = inputs('weight')
    pri = []
    for i in range(len(y)):
        with np.load(PRIOR/f'libri/{i}.npz') as f:
            pri.append([f['pitch'][0,0],f['dsp'][0,1]])
    p,s = np.array(pri).T
    a,b = np.array(list(combinations(range(len(y)),2))).T
    seen = np.zeros(len(a))
    curves,pairs = {},{}
    for r in range(10):
        for k in range(5):
            with np.load(DIR/f'{r}-{k}.npz') as raw:
                ids = raw['te'][::2]
                use = ids[a]&ids[b]
                seen += use
                group = {name:raw[name] for name in ['ref',*KINDS]}
                for name in KINDS[:4]:
                    group[name+'_half'] = (group[name]+group['ref'])/2
                for name,v in group.items():
                    h = np.zeros((130,2))
                    h[ids] = v.reshape(-1,2)
                    curves.setdefault(name,np.zeros_like(h))[:] += h/10
                    pairs.setdefault(name,np.zeros((len(a),2)))[use] += h[a[use]]-h[b[use]]
    np.testing.assert_allclose(curves['ref'],np.load(ROOT/'router.npz')['044'],atol=.00005)
    table = metrics(np.stack(list(curves.values())),y,'weight')
    table.insert(0,'method',list(curves))
    right = np.stack(list(pairs.values()))*(y[a]-y[b])[:,None]>0
    for name,use in indicators(y,p,s,a,b).items():
        ok = use&(seen>0)
        table['o_pair_'+name],table['s_pair_'+name] = right[:,ok].sum(1).T
    table.to_csv(ROOT/'sets.csv',index=False)
    save(ROOT/'sets.npz',**curves)
    print(table[['method','o_correct','s_correct','o_rare','s_rare','o_mae','s_mae',
                 'o_light','s_light','o_false_light','s_false_light','o_pair_both','s_pair_both']].round(3).to_string(index=False))


if __name__=='__main__':
    torch.set_num_threads(1)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.34)
    experiment(device)
    evaluate()
