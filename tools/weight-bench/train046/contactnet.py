"""Cross-corpus acoustic prediction of two EGG thresholds. No vocal-weight supervision."""
import argparse
import time
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import torch
from torch import nn
from torch.nn import functional as F
from pulses import FOLDER
from grid import ROOT,population,save

KINDS = ['pitch','shape','tabular','wave','filtered','wave_shape','paired','paired_no_pitch']


def records(corpora):
    rows = []
    features = {k:[] for k in ['tab','wave','labels']}
    ids = []
    for name in corpora:
        folder = FOLDER/name
        if name=='avid':
            files = sorted(folder.glob('*.npz'))
            assert len(files)==len(list((ROOT/'avid/records').glob('*.npz')))
        else:
            meta = population('weight' if name=='libri' else 'contact')
            files = [folder/f'{i}.npz' for i in meta.i]
        for i,path in enumerate(files):
            with np.load(path) as raw:
                person = raw['person'].item()
                key = raw['key'].item()
                if name=='avid':
                    dev = int(person)<=30
                    ref = float(raw['c35'])
                    person = 'avid'+str(person)
                else:
                    assert key==meta.key[i]
                    dev = name=='ptdb' and int(str(person)[-2:])<=6
                    ref = meta.contact[i] if name=='ptdb' else np.nan
                for c in range(2):
                    for k in features:
                        features[k].append(raw[k+str(c)])
                    ids.append(np.full(len(features['tab'][-1]),len(rows),int))
                    rows.append(dict(corpus=name,person=person,development=dev,reference=ref,key=key,mic=c))
    return pd.DataFrame(rows),np.concatenate(ids),{k:np.concatenate(v) for k,v in features.items()}


class ContactNet(nn.Module):
    def __init__(self,kind):
        super().__init__()
        self.kind = kind
        self.channels = 2 if kind in ['wave_shape','paired','paired_no_pitch'] else int(kind in ['wave','filtered'])
        self.tabular = dict(pitch=1,shape=61,tabular=86,wave=0,filtered=0,wave_shape=86,
                            paired=86,paired_no_pitch=61)[kind]
        if self.channels:
            self.conv = nn.Sequential(nn.Conv1d(self.channels,24,9,3,4),nn.SiLU(),
                                      nn.Conv1d(24,32,7,2,3),nn.SiLU(),
                                      nn.Conv1d(32,48,7,2,3),nn.SiLU())
        dims = self.tabular+96*int(self.channels>0)
        self.head = nn.Sequential(nn.Linear(dims,96),nn.SiLU(),nn.Dropout(.18),
                                  nn.Linear(96,32),nn.SiLU(),nn.Linear(32,2))

    def forward(self,x,w):
        data = []
        if self.tabular:
            data.append(x[:,-1:] if self.kind=='pitch' else x[:,:self.tabular])
        if self.channels:
            if self.kind=='filtered':
                w = w[:,1:]
            h = self.conv(w[:,:self.channels])
            data.extend([h.mean(-1),h.std(-1)])
        return self.head(torch.cat(data,1))


def learn(df,ids,features,kind,source,device,seed,steps):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    active = df.development.values
    if source!='both':
        active = active&(df.corpus.values==source)
    use = active[ids]&(features['labels'][:,0]>0)
    assert 'libri' not in set(df.corpus[active])
    labels = features['labels'][:,1:]
    tab = features['tab']
    mu,sd = tab[use].mean(0,dtype=float),tab[use].std(0,dtype=float).clip(.01)
    offset,scale = labels[use].mean(0,dtype=float),labels[use].std(0,dtype=float).clip(.01)
    x = torch.tensor(((tab-mu)/sd).clip(-5,5),dtype=torch.float32,device=device)
    y = torch.tensor((labels-offset)/scale,dtype=torch.float32,device=device)
    net = ContactNet(kind).to(device)
    opt = torch.optim.AdamW(net.parameters(),lr=.0022,weight_decay=.03)
    candidates = np.flatnonzero(use)
    assert len(candidates)>5000
    # Match two independently chosen frames from the same development speaker.
    who = pd.factorize(df.person)[0][ids]
    paired = kind.startswith('paired')
    if paired:
        bins = [np.flatnonzero(use&(who==i)) for i in np.unique(who[use])]
        batches = [rng.choice(v,size=(2,steps,8)) for v in bins if len(v)>100]
        pool = np.concatenate(batches,axis=-1).transpose(1,0,2).reshape(steps,-1)
    else:
        pool = rng.choice(candidates,size=(steps,512))
    def wave(ix):
        if not net.channels:
            return None
        return torch.as_tensor(features['wave'][ix],device=device,dtype=torch.float32)
    for it,ix in enumerate(pool):
        if it==int(.75*steps):
            for g in opt.param_groups:
                g['lr'] *= .25
        t = torch.as_tensor(ix,device=device)
        pred = net(x[t],wave(ix))
        loss = F.smooth_l1_loss(pred,y[t],beta=.6)
        if paired:
            p1,p2 = pred.chunk(2)
            a,b = y[t].chunk(2)
            loss += .75*F.smooth_l1_loss(p1-p2,a-b,beta=.6)
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
    net.eval()
    totals = np.zeros((len(df),2))
    with torch.no_grad():
        for i in range(0,len(ids),512):
            ix = slice(i,i+512)
            z = net(x[ix],wave(ix)).cpu().numpy()*scale+offset
            # Keep ALL microphone frames at inference, including unreliable EGG times.
            np.add.at(totals,ids[ix],z)
    v = totals/np.bincount(ids)[:,None]
    path = ROOT/'contact-models'/f'{source}-{kind}-{seed}.npz'
    save(path,mu=mu,sd=sd,offset=offset,scale=scale,pred=v,
         **{k:p.detach().cpu().numpy() for k,p in net.state_dict().items()})
    return v


def evaluate(df,scores):
    rows = []
    for name,v in scores.items():
        for (c,mic),g in df[~df.development & df.corpus.ne('libri')].groupby(['corpus','mic']):
            val = v[g.index,0]
            rho = spearmanr(val,g.reference).statistic
            local = [spearmanr(v[h.index,0],h.reference).statistic for _,h in g.groupby('person')]
            rows.append(dict(corpus=c,mic=mic,model=name,n=len(g),speakers=len(local),
                             within=np.nanmedian(local),rho=rho,
                             mae=abs(val-g.reference.values).mean(),positive=(np.array(local)>0).sum()))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--steps',type=int,default=1400)
    parser.add_argument('--seeds',type=int,default=3)
    parser.add_argument('--sources',nargs='+',default=['ptdb','avid','both'])
    args = parser.parse_args()
    torch.set_num_threads(1)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.21)
    start = time.monotonic()
    df,ids,x = records(['ptdb','libri','avid'])
    print('Frames',len(ids),'EGG usable',int(x['labels'][:,0].sum()),'device',device,flush=True)
    df.to_csv(ROOT/'contactnet-rows.csv',index=False)
    scores = {}
    for source in args.sources:
        for kind in KINDS:
            key = source+'-'+kind
            parts = []
            for seed in range(46600,46600+args.seeds):
                path = ROOT/'contact-models'/f'{key}-{seed}.npz'
                if path.exists():
                    with np.load(path) as raw:
                        result = raw['pred']
                    assert len(result)==len(df)
                else:
                    result = learn(df,ids,x,kind,source,device,seed,args.steps)
                parts.append(result)
            scores[key] = np.mean(parts,0)
            print(key,round(time.monotonic()-start,1),flush=True)
        report = evaluate(df,scores)
        report.to_csv(ROOT/'contactnet.csv',index=False)
        save(ROOT/'contactnet.npz',**scores)
    print(report.query('mic==0').round(3).to_string(index=False),flush=True)


if __name__=='__main__':
    main()
