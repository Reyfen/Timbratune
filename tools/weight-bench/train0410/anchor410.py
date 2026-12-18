"""Compute matched correction targets with each outer test group excluded."""
import numpy as np
from hybrid049 import read,PATH
from fit49 import Fold,selections
from time49 import DIR,OLD,read as cache
from combined49 import model,adjusted,mix
from freeze import verify,OUT
from panel47 import KEEP,plan

ROOT = OUT/'weight0410'


def development():
    d = read('dev')
    d['x'] = d['x'][:,PATH]
    d['pulse'] = np.concatenate([cache(DIR/f'{name}/rated.npz')['x'] for name in ['pulse','edits']],axis=1)
    return d


def run():
    verify()
    ROOT.mkdir(exist_ok=True)
    data = development()
    stack = cache(OLD/'stack.npz')
    t = data['seconds']
    z,h,y,groups = (data[key] for key in ['x','pulse','y','blocks'])
    np.testing.assert_array_equal(groups,plan()[:,KEEP])
    assert z.shape==(125,8,530) and h.shape==(125,8,86)
    ref = read('rounds')['adjusted']
    scores = np.zeros((10,5,125,8))
    # Fit the nuisance loss only on changes in training speakers. Held-out predictions
    # are reconstructed and verified, never used to fit a correction.
    choice = selections()
    for r,group in enumerate(groups):
        for k in range(5):
            test = group==k
            engine = Fold(5*r+k,choice)
            np.testing.assert_array_equal(engine.train,KEEP[~test])
            inner = stack['inner'][r,k,~test].mean(-1,dtype=float)
            params = model(h[~test],z[~test,:,0],y[~test,None]-inner)
            b = engine.predict(*np.split(z.reshape(-1,530),[374,410],axis=1)).reshape(125,8,3)
            q = adjusted(h,z[...,0],b.mean(-1),params)
            scores[r,k] = mix(q,b[...,2],t[:,None])
            np.testing.assert_allclose(scores[r,k,test],ref[r,test],atol=5.e-5)
        print('Replayed',r+1,flush=True)
    np.savez(ROOT/'anchors.npz',p=scores,reference=ref,blocks=groups)


if __name__=='__main__':
    run()
