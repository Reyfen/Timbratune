"""Cross the waveform treatment separately for each branch of the earlier blend."""
import time
import numpy as np
import torch
from common import speech,kernel,weights,ridge
from networks import fit,select,SINGLE,PAIRS
from classical import masks
from grid import ROOT,save
from assess import metrics

VIEWS = ['original','vocoder','flat','fixed']


def main():
    torch.set_num_threads(1)
    start = time.monotonic()
    f,y,_,long,_ = speech()
    cam = {name:(f['cam'] if name=='original' else f[name+'_cam']) for name in VIEWS}
    source = {name:(f['reduced'] if name=='original' else f[name+'_source'][:,:36]) for name in VIEWS}
    methods = {}
    for rep in range(10):
        with np.load(ROOT/f'fusion/{rep}.npz') as raw:
            g = raw['group']
            reference = raw['044'][0]
            prev = raw['harmonics'][0]
        dest = ROOT/f'resynthesis/{rep}.npz'
        if not dest.exists():
            train = masks(g)
            acoustic = {k:np.zeros(len(g)) for k in cam}
            harmonics = {'original':prev}
            for k in range(5):
                tr = np.flatnonzero(g!=k)
                te = np.flatnonzero(g==k)
                fixed = kernel(f['aux'],tr)+kernel(f['mel'],tr)
                w = weights(y[tr//2],long[tr//2])
                for name,x in cam.items():
                    K = (fixed+kernel(x,tr))/3
                    acoustic[name][te] = 1+6*ridge(K,tr,te,y[tr//2],w)[:,0]
            for name in VIEWS[1:]:
                network = fit(source[name],y.repeat(2),long.repeat(2),train,'cpu')
                values,_ = select(network,g,SINGLE+PAIRS)
                harmonics[name] = 1+6*values[:,3]
            acoustic['mean'] = np.mean(list(acoustic.values()),0)
            harmonics['mean'] = np.mean(list(harmonics.values()),0)
            save(dest,**{a+'_'+b:.5*(u+v) for a,u in acoustic.items() for b,v in harmonics.items()})
        with np.load(dest) as preds:
            np.testing.assert_allclose(preds['original_original'],reference,atol=.00005)
            for k in preds.files:
                methods.setdefault(k,np.zeros((130,2)))[:] += preds[k].reshape(-1,2)/10.
        print(rep,round(time.monotonic()-start,1),flush=True)
    table = metrics(np.stack(list(methods.values())),1+6*y,'weight')
    table.insert(0,'method',list(methods))
    table.to_csv(ROOT/'resynthesis.csv',index=False)
    save(ROOT/'resynthesis.npz',**methods)
    print(table[['method','o_correct','s_correct','o_rare','s_rare','o_mae','s_mae',
                 'o_light','s_light','o_false_light','s_false_light']].round(3).to_string(index=False))


if __name__=='__main__':
    main()
