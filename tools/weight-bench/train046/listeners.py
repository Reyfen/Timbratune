"""Train only on acoustic inputs. Compare a mean, vote distributions and auxiliary ratings."""
import time
import numpy as np
import pandas as pd
import torch
from torch.nn import functional as F
from scipy.special import expit
from scipy.stats import spearmanr
from sklearn.metrics import roc_auc_score
from common import speech
from grid import ROOT,OUT,BANDS,inputs,save
from assess import metrics,weight_info


def votes():
    d = pd.read_csv(OUT/'vi.tsv',sep='\t')
    raw = 8-np.stack([d[k].str.split('-',expand=True).astype(float).values
                      for k in d.columns[1:]],axis=1)
    assert d.columns[7]=='thick-thin'
    return raw[:,[6,0,1,2,3,4,5,7,8,9]]


def fit(blocks,v,train,mode,seed=46466):
    torch.manual_seed(seed)
    n = len(train)
    seeds = 3
    tensor = lambda a: torch.as_tensor(np.asarray(a),dtype=torch.float32)
    batch = lambda a: tensor(a).repeat_interleave(seeds,dim=0)
    mask = batch(train/train.sum(1,keepdims=True))
    def norm(a,t):
        u = ((a-a[t].mean(0))/a[t].std(0).clip(.01)).clip(-4,4)
        return u/np.sqrt(a.shape[1])
    z = batch([np.column_stack([norm(a,t) for a in blocks]) for t in train])
    y = tensor(v.mean(2))
    zones = np.digitize(v[:,0].mean(1),BANDS)
    # Loss and balancing see training speakers only. Weight selection averages across microphones.
    w = np.array([(len(zones[t])/(3*np.bincount(zones[t],minlength=3).clip(1)[zones])) for t in train])
    w = batch(w)
    w = w/(mask*w).sum(1,keepdims=True)
    if mode=='mean':
        out = 1
    elif mode=='four':
        out = 4
    elif mode=='multi':
        out = 60
    else:
        out = 6
    distribution = tensor((v[:,:10 if mode=='multi' else 1,:,None]>np.arange(1,7)).mean(2))
    dims = [z.shape[2],96,32,out]
    pars = []
    for j,(a,b) in enumerate(zip(dims,dims[1:])):
        scale = np.sqrt(1.6/(a if j else len(blocks)))
        pars.extend([(torch.randn(n*seeds,a,b)*scale).requires_grad_(),
                     torch.zeros(n*seeds,1,b,requires_grad=True)])
    def predict(training):
        u = z
        for i in [0,2,4]:
            u = torch.bmm(F.dropout(u,.12 if i==0 else .30,training),pars[i])+pars[i+1]
            if i<4:
                u = F.silu(u)
        if mode in ['mean','four']:
            return 4+u.mean(2),u
        ux = u.reshape(n*seeds,len(v),-1,6)
        prob = torch.sigmoid(ux)
        return 1+prob[:,:,0].sum(2),ux
    opt = torch.optim.AdamW(pars,lr=.0035,weight_decay=.06)
    for step in range(44):
        score,detail = predict(True)
        goal = F.smooth_l1_loss(score,y[None,:,0].expand_as(score),beta=.55,reduction='none')
        objective = goal*(1 if mode=='unweighted' else w)
        if mode=='four':
            objective += .6*(detail+4-tensor(v[:,0])).abs().mean(2)
        elif mode!='mean':
            ce = F.binary_cross_entropy_with_logits(detail,distribution[None].expand_as(detail),
                                                     reduction='none').mean(3)
            objective += 2*ce[:,:,0]
            if mode=='multi':
                objective += 2*ce[:,:,1:].mean(2)
        channel = (score[:,::2]-score[:,1::2]).square()
        total = (mask*objective).sum()+.85*(mask[:,::2]*channel).sum()
        opt.zero_grad(set_to_none=True)
        total.backward()
        opt.step()
    with torch.no_grad():
        score,detail = predict(False)
        def pool(u):
            return u.reshape(n,seeds,len(v),-1).mean(1).numpy()
        p = pool(score)[:,:,0]
        if mode=='mean':
            return p,np.zeros_like(p)
        if mode=='four':
            return p,pool(detail).std(2)
        # Expected disagreement from the survival distribution. Enforce monotonicity.
        prob = -np.sort(-pool(detail[:,:,0].sigmoid()),axis=-1)
        mass = -np.diff(np.concatenate([np.ones((*p.shape,1)),prob,np.zeros((*p.shape,1))],axis=2),axis=2)
        return p,np.sqrt((mass*(np.arange(1,8)-p[:,:,None])**2).sum(2))


def main():
    torch.set_num_threads(1)
    f,y,_,_,group = speech()
    x,truth = inputs('weight')
    raw = votes()
    assert np.allclose(truth,raw[:,0].mean(1))
    sd = raw[:,0].std(1)
    print('Vote spread',np.quantile(sd,[0,.25,.5,.75,1]))
    paths = dict(harmonics=[f['reduced']],
                 acoustic=[f[k] for k in ['aux','mel','cam','reduced']],
                 extended=[f[k] for k in ['aux','mel','cam','reduced','flat_cam']]+[
                    x[:,:,i].reshape(260,-1).astype(float) for i in [62,134,206,278]])
    start = time.monotonic()
    predictions,uncertainty = {},{}
    for a,blocks in paths.items():
        for mode in ['mean','four','votes','multi','unweighted']:
            name = a+'_'+mode
            dest = ROOT/'listeners'/f'{name}.npz'
            if not dest.exists():
                rng = np.random.default_rng(43300)
                rows = []
                for rep in range(10):
                    g = (group if rep==0 else rng.permutation(np.arange(130)%5)).repeat(2)
                    train = g[None]!=np.arange(5)[:,None]
                    p,u = fit(blocks,raw.repeat(2,axis=0),train,mode)
                    rows.append(np.stack([v[g,np.arange(len(g))] for v in (p,u)]))
                save(dest,results=np.stack(rows))
            p,u = np.load(dest)['results'].mean(0)
            predictions[name] = p.reshape(-1,2)
            uncertainty[name] = u.reshape(-1,2)
            print(name,round(time.monotonic()-start,1),flush=True)
    baseline = 1+6*np.load(OUT/'weight044/repeated.npz')['blend_reduced'].reshape(-1,2)
    for key in list(predictions):
        predictions[key+'_blend'] = .5*(predictions[key]+baseline)
    report = metrics(np.stack(list(predictions.values())),truth,'weight')
    report.insert(0,'method',list(predictions))
    report.to_csv(ROOT/'listeners.csv',index=False)
    save(ROOT/'listeners.npz',**predictions)
    measures = []
    for name,u in uncertainty.items():
        if not u.any():
            continue
        for j in range(2):
            hit = np.digitize(baseline[:,j],BANDS)==np.digitize(truth,BANDS)
            measures.append(dict(model=name,mic=j,spread_rho=spearmanr(u[:,j],sd).statistic,
                                 auc=roc_auc_score(hit,-u[:,j]),right_top65=hit[np.argsort(u[:,j])[:65]].sum()))
    pd.DataFrame(measures).to_csv(ROOT/'listener-confidence.csv',index=False)
    print(report[['method','o_correct','s_correct','o_light','s_light','o_false_light','s_false_light',
                  'o_rare','s_rare','o_mae','s_mae']].round(3).to_string(index=False),flush=True)


if __name__=='__main__':
    main()
