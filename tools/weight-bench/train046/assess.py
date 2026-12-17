"""Evaluate the selection procedure itself. Never choose on the outer speakers."""
import argparse
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from grid import ROOT,PRIOR,OUT,TARGETS,GRID,definition,population,folds,inputs,BANDS,save
from classical import ALGORITHMS
NEURAL = ['small','medium','large','ordinal','residual']
FAMILIES = ALGORITHMS+NEURAL


def load_scores(target):
    results = []
    for i in range(len(GRID[target])):
        with np.load(ROOT/'classic'/target/f'{i}.npz') as c,np.load(ROOT/'nets'/target/f'{i}.npz') as n:
            results.extend([c[k] for k in ALGORITHMS]+[n[k] for k in NEURAL])
    a = np.stack(results)
    return a.reshape(len(a),6,-1,2).astype(float)


def rho(x,y):
    # Rank columns of arbitrary batches independently across recordings.
    a = rankdata(x,axis=-2)
    a -= a.mean(-2,keepdims=True)
    b = rankdata(y)-(.5+.5*len(y))
    return np.einsum('...ij,i->...j',a,b)/np.maximum(
        np.sqrt((a*a).sum(-2)*(b*b).sum()),1.e-14)


def loss(p,y,target):
    # Same cost on both paths. Disagreement term is deliberately secondary.
    assert p.ndim==3 and np.isfinite(p).all()
    error = abs(p-y[None,:,None]).mean((1,2))
    drift = abs(p[:,:,0]-p[:,:,1]).mean(1)
    if target=='weight':
        delta = abs(np.digitize(p,BANDS)-np.digitize(y,BANDS)[None,:,None])
        avg = (delta>0).mean((1,2))
        rates = [np.mean(delta[:,np.digitize(y,BANDS)==k]>0,(1,2)) for k in range(3)]
        return error+.8*avg+.8*np.mean(rates,0)+3*(delta>1).mean((1,2))+.12*drift
    return (error+.12*drift)/y.std()+.65*(1-rho(p,y).mean(1))


def weight_info():
    with np.load(OUT/'kit-build/WeightLab/data/corpus.npz') as data:
        long = data['seconds'][264:524:2]>=10
    size = np.array([np.load(PRIOR/'libri'/f'{i}.npz')['dsp'][0,1] for i in range(130)])
    y = population('weight').weight.values
    atypical = ((size>=np.median(size))&(y<3.4))|((size<np.median(size))&(y>=4.6))
    assert long.sum()==16 and atypical.sum()==11
    return long,atypical


def metrics(values,y,target):
    result = {}
    rs = rho(values,y)
    result['drift'] = abs(values[:,:,0]-values[:,:,1]).mean(1)
    if target=='weight':
        long,rare = weight_info()
    for mic,key in enumerate(['o','s']):
        p = values[:,:,mic]
        e = abs(p-y)
        result[key+'_rho'] = rs[:,mic]
        result[key+'_mae'] = e.mean(1)
        if target=='weight':
            a,b = np.digitize(p,BANDS),np.digitize(y,BANDS)
            hit = a==b
            for name,mask in zip(['light','middle','heavy','rare','long'],[b==0,b==1,b==2,rare,long]):
                result[key+'_'+name] = hit[:,mask].sum(1)
            result[key+'_correct'] = hit.sum(1)
            result[key+'_opposite'] = (abs(a-b)==2).sum(1)
            result[key+'_false_light'] = ((a==0)&(b!=0)).sum(1)
            result[key+'_big'] = (e>1).sum(1)
            result[key+'_balanced'] = np.mean([hit[:,b==k].mean(1) for k in range(3)],axis=0)
    if target=='weight':
        result['flips'] = (np.diff(np.digitize(values,BANDS),axis=2)!=0).sum((1,2))
    return pd.DataFrame(result)


def nested(scores,target,y,group):
    models = np.tile(FAMILIES,len(GRID[target]))
    scores_by_method = {}
    selections = []
    held = {}
    inner = {}
    for k in range(5):
        tr,te = group!=k,group==k
        val = scores[:,k+1][:,tr]
        cost = loss(val,y[tr],target)
        rank = np.argsort(cost,kind='stable')
        top = [rank[models[rank]==kind][0] for kind in FAMILIES]
        chosen = {kind:[i] for kind,i in zip(FAMILIES,top)}
        chosen.update(best=rank[:1],top25=rank[:25],diverse=top,
                      rule_plus=[top[0],*top[1:]],classical=top[:4],neural=top[4:])
        distinct = []
        for i in rank:
            if all(i//9!=j//9 for j in distinct):
                distinct.append(i)
            if len(distinct)==25:
                break
        chosen['top25unique'] = distinct
        for pos,i in enumerate(distinct):
            selections.append(dict(fold=k,rank=pos+1,method=models[i],config=i//9,cost=cost[i]))
        for name,indices in chosen.items():
            idx = np.array(indices,dtype=int)
            pred = scores[idx,0][:,te].mean(0)
            if name=='rule_plus':
                pred = .6*pred+.4*scores[idx[0],0,te]
            scores_by_method.setdefault(name,np.zeros((len(y),2)))[te] = pred
        held[k] = scores[top,0][:,te]
        inner[k] = val[top]
    return scores_by_method,pd.DataFrame(selections),held,inner


def benchmark(target):
    df = population(target)
    y = df[target].to_numpy()
    scores = load_scores(target)
    group = folds(target)
    assert np.isfinite(scores[:,0]).all()
    table = metrics(scores[:,0],y,target)
    table.insert(0,'config',np.repeat(np.arange(len(GRID[target])),len(FAMILIES)))
    table.insert(1,'method',np.tile(FAMILIES,len(GRID[target])))
    table['exploratory_cost'] = loss(scores[:,0],y,target)
    table.merge(definition(target),on='config').to_csv(ROOT/(target+'-screen.csv'),index=False)
    pred,selected,held,inner = nested(scores,target,y,group)
    selected.merge(definition(target),on='config').to_csv(ROOT/(target+'-shortlist.csv'),index=False)
    # Rule without slope/intercept fitting only supplies ranks. No unit conversion claim.
    unc = inputs(target)[0][:,:,:,0].transpose(2,0,1)
    raw = pd.DataFrame(rho(unc,y),columns=['original_rho','simulated_rho'])
    raw.join(definition(target)).to_csv(ROOT/(target+'-unfitted.csv'),index=False)
    if target=='weight':
        with np.load(OUT/'weight044/repeated.npz') as prev:
            pred['044'] = (1+6*prev['blend_reduced']).reshape(-1,2)
    result = metrics(np.stack(list(pred.values())),y,target)
    result.insert(0,'method',list(pred))
    result.to_csv(ROOT/(target+'-nested.csv'),index=False)
    save(ROOT/(target+'-nested.npz'),**pred)
    keys = ['method','o_mae','s_mae','o_rho','s_rho']
    if target=='weight':
        keys += ['o_correct','s_correct','o_rare','s_rare','o_light','s_light','o_false_light','s_false_light']
    print(target,flush=True)
    print(result[keys].round(3).to_string(index=False),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('targets',nargs='*',default=TARGETS)
    for target in parser.parse_args().targets:
        benchmark(target)
