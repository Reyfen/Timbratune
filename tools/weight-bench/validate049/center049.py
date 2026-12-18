"""Paired listener checks for pitch centering. Use only outer held-out checkpoints."""
import numpy as np
from pitch049 import render_all,CACHE,ROOT,verify
from grid import population
from panel47 import KEEP
from fit49 import Fold,selections
from hybrid049 import read,PATH
from time49 import DIR,OLD,read as cache
from combined49 import model,adjusted,mix


def run():
    verify()
    files = population('weight').key
    keys = [f'dev-{j}-{files[i]}' for i in KEEP for j in [0,1]]
    assert len(set(keys))==250
    render_all(keys)
    u = [cache(CACHE/(key+'.npz')) for key in keys]
    z = np.stack([v['x'] for v in u]).astype(float).reshape(125,2,3,-1)
    h = np.stack([v['pulse'] for v in u]).reshape(125,2,3,-1)
    old = np.stack([v['old'] for v in u]).reshape(125,2,3)
    d = read('dev')
    stack = cache(OLD/'stack.npz')
    pulse = np.concatenate([cache(DIR/f'{name}/rated.npz')['x'] for name in ['pulse','edits']],axis=1)
    selections0 = selections()
    p = np.full((10,125,2,3),np.nan)
    f = d['x'][:,PATH,0]
    for r,group in enumerate(d['blocks']):
        for k in range(5):
            test = group==k
            engine = Fold(5*r+k,selections0)
            assert not np.isin(KEEP[test],engine.train).any()
            inner = stack['inner'][r,k,~test].mean(-1,dtype=float)
            params = model(pulse[~test],f[~test],d['y'][~test,None]-inner)
            b = engine.predict(*np.split(z[test].reshape(-1,530),[374,410],axis=1)).reshape(25,2,3,3)
            v = adjusted(h[test],z[test,...,0],b.mean(-1),params)
            p[r,test] = mix(v,b[...,2],d['seconds'][test,None,None])
    assert np.isfinite(p).all()
    np.testing.assert_allclose(p.mean(0)[:,0,0],d['base'][:,2],atol=5.e-5)
    np.savez(ROOT/'center.npz',p=p,old=old)
    print('Pitch controls replayed across ten held-out rounds.')


if __name__=='__main__':
    run()
