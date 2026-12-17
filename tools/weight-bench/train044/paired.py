"""Learn differences from public song pairs only, holding out both titles and singers."""
from itertools import combinations
import numpy as np
import pandas as pd
import torch
from torch.nn import functional as F
from common import OUT, ROOT, OLD, features
from accuracy import design


def schedule(pairs):
    person = pairs.person.values
    splits = []
    rng = np.random.default_rng(44541)
    for rep in range(3):
        fold = rng.permutation(np.arange(22)%5)
        for a,b in combinations(range(1,7),2):
            common = (~pairs.song1.isin([a,b]) & ~pairs.song2.isin([a,b])).to_numpy()
            test = ((pairs.song1==a) & (pairs.song2==b)).to_numpy()
            for k in range(5):
                tr = np.flatnonzero(common & (fold[person]!=k))
                te = np.flatnonzero(test & (fold[person]==k))
                assert not np.intersect1d(person[tr],person[te]).size
                assert not np.isin(pairs.iloc[tr][['song1','song2']],[a,b]).any()
                splits.append((tr,te))
    return splits


def fit(x,index,y,splits,device):
    # Shared 32 and 16 unit branches. Center and scale on the training songs.
    # Comparing two outputs automatically negates the result on reversal.
    torch.manual_seed(4489)
    def tensor(z):
        return torch.as_tensor(z,device=device,dtype=torch.float32)
    scores = np.zeros((len(y),2))
    seen = np.zeros(len(y))
    for start in range(0,len(splits),25):
        part = splits[start:start+25]
        mask = np.zeros((len(part),len(y)))
        inputs = []
        for j,(tr,te) in enumerate(part):
            mask[j,tr] = 1.
            rows = np.unique(index[tr])
            assert not np.intersect1d(rows,index[te]).size
            inputs.append(((x-x[rows].mean(0))/x[rows].std(0).clip(.01)).clip(-4,4))
        v = tensor(np.stack(inputs))
        w = tensor(mask)[:,:,None]
        target = tensor(y)[None,:,None]
        params = []
        for a,b in [(v.shape[-1],32),(32,16),(16,1)]:
            params.extend([(torch.randn((len(part),a,b),device=device)/np.sqrt(a)).requires_grad_(),
                           torch.zeros((len(part),1,b),device=device,requires_grad=True)])
        opt = torch.optim.AdamW(params,lr=.009,weight_decay=.04)
        idx = torch.tensor(index,device=device,dtype=torch.long)
        def predict(training):
            h = v
            for i in [0,2,4]:
                h = torch.bmm(F.dropout(h,.18,training),params[i])+params[i+1]
                if i<4:
                    h = F.silu(h)
            p = h[:,:,0]
            a,b = p[:,idx[:,:,0]],p[:,idx[:,:,1]]
            return a-b
        for _ in range(48):
            change = predict(True)
            error = F.smooth_l1_loss(change,target.expand_as(change),beta=.6,reduction='none')
            stability = (change[:,:,:1]-change[:,:,1:]).square()
            rank = F.softplus(-change*target.sign()*2)*target.abs().clamp(max=1)
            loss = (w*(error+.3*rank+.35*stability)).sum()/len(y)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        with torch.no_grad():
            pred = predict(False).cpu().numpy()
        for j,(_,te) in enumerate(part):
            scores[te] += pred[j,te]
            seen[te] += 1
    assert (seen==3).all()
    return scores/seen[:,None]


def main():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(2)
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.25)
    pairs = design()
    a = 2*(6*pairs.person+pairs.song1-1).to_numpy()
    b = 2*(6*pairs.person+pairs.song2-1).to_numpy()
    index = np.stack([np.c_[a,b],np.c_[a+1,b+1]],axis=1)
    y = pairs.gap.values
    with np.load(OUT/'kit-build/WeightLab/data/corpus.npz') as data:
        assert np.allclose((data['y'][a]-data['y'][b])*9,y,atol=1.e-5)
    splits = schedule(pairs)
    f = features('sing')
    x = np.load(OLD/'song-acoustics.npy').astype(float)
    assert np.corrcoef(f['frames'][:,1],2**x[:,0])[0,1]>.98
    ps = np.c_[f['frames'][:,1], np.sqrt(1500*2500/(x[:,2]*x[:,3]))]
    f.update(acoustic=x, ps_reduced=np.c_[ps,f['reduced']], combined=np.c_[f['source'],x])
    methods = {}
    with np.load(OLD/'cross/changes.npz') as d:
        for name in ['032','041','richer','recheck']:
            methods[name] = np.column_stack([d[name+'-'+path] for path in ['clean','medium']])
    methods['043'] = (2*methods['041']+methods['richer']+methods['recheck'])/4
    for name in ['raw','smooth','partial','reduced','source','ps_reduced','acoustic','combined']:
        methods[name] = fit(f[name],index,y,splits,device)
        methods[name+'+043'] = (methods[name]+methods['043'])/2
        print(device,'done',name,flush=True)
    records = []
    valid = abs(y)>1.e-6
    large = abs(y)>=1
    oppose = large & (y*pairs.st.values>0)
    for key,p in methods.items():
        for j in range(2):
            hit = p[:,j]*y>0
            records.append(dict(model=key,mic=j,correct=hit[valid].sum(),reversed=(~hit[large]).sum(),
                                opposed=hit[oppose].sum(),mae=abs(p[:,j]-y).mean() if key!='032' else np.nan))
    df = pd.DataFrame(records)
    print(df.pivot(index='model',columns='mic',values=['correct','reversed','opposed']).to_string())
    df.to_csv(ROOT/'paired.csv',index=False)
    np.savez(ROOT/'paired.npz',**methods)


if __name__=='__main__':
    main()
