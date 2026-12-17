"""Fit and save full-data specialists strictly for transfer away from training corpora."""
import argparse
import time
import numpy as np
import pandas as pd
from scipy.special import expit
from grid import ROOT,TARGETS,inputs,save
from classical import rule
from asymmetric import coefficients

DIR = ROOT/'models'


def train(key):
    import torch
    from nets import fit
    torch.set_num_threads(1)
    screen = pd.read_csv(ROOT/f'{key}-screen.csv')
    chosen = screen.sort_values('exploratory_cost').drop_duplicates('config').head(5)
    x,y = inputs(key)
    y = y.repeat(2)
    tr = np.ones(len(y),bool)
    for i in chosen.config:
        z = x[:,:,i].reshape(len(y),-1).astype(float)
        for method in ['medium','residual']:
            path = DIR/f'{key}-{i}-{method}.npz'
            if path.exists():
                continue
            results = fit(z,y,tr[None],key,method,'cpu',checkpoint=path)
            np.testing.assert_allclose(replay(path,z),results.mean(1)[0],atol=.0002,rtol=.00005)
        slope,bias = rule(z[:,0],y)
        save(DIR/f'{key}-{i}-linear.npz',rule=np.array([slope,bias]),ridge=coefficients(z,y,tr))
    chosen.to_csv(DIR/f'{key}.csv',index=False)


def replay(path,z):
    with np.load(path) as a:
        x = ((z-a['mean'])/a['sd']).clip(-4,4).astype('f')
        for j in (0,2,4):
            x = x@a[f'p{j}']+a[f'p{j+1}']
            if j<4:
                x = x*expit(x)
        y = x[:,:,0].mean(0)*a['spread'][0,0]
        if a['kind'].item()=='residual':
            slope,bias = a['affine'][0]
            y = y+slope*z[:,0]+bias
        else:
            y = y+a['loc'][0,0]
    return y


def predict(key,x):
    assert x.ndim==3 and np.isfinite(x).all()
    configs = pd.read_csv(DIR/f'{key}.csv').config.values
    out = {k:[] for k in ['medium','residual','rule','ridge']}
    for i in configs:
        z = x[:,i].astype(float)
        for method in ['medium','residual']:
            out[method].append(replay(DIR/f'{key}-{i}-{method}.npz',z))
        with np.load(DIR/f'{key}-{i}-linear.npz') as raw:
            slope,bias = raw['rule']
            out['rule'].append(slope*z[:,0]+bias)
            w = raw['ridge']
            out['ridge'].append(z@w[:-1]+w[-1])
    return {k:np.mean(v,0) for k,v in out.items()}


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('targets',nargs='*',default=TARGETS)
    start = time.monotonic()
    for name in parser.parse_args().targets:
        train(name)
        print(name,round(time.monotonic()-start,1),flush=True)
