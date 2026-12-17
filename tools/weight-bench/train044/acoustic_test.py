"""Paired ablations. Use the same folds, weighting, kernels and listener labels."""
import numpy as np
import pandas as pd
from common import BANDS, ROOT, OLD, CASES, features, speech, kernel, ridge, report, partitions, weights


def shifts(score):
    v = score.reshape(37,len(CASES))
    counts = {}
    for j,key in enumerate(CASES[1:],1):
        a,b = v[:,j], v[:,5 if key in ['high','low'] else 0]
        counts[key] = (np.digitize(a,BANDS)!=np.digitize(b,BANDS)).sum()
        counts[key+'_delta'] = 6*np.median(abs(a-b))
    return counts


def run():
    f,y,g,long,folds = speech()
    c = features('controls')
    with np.load(OLD/'matrix.npz') as data:
        x = data['stress'][:,:374].astype(float)
    c.update(aux=x[:,:22],mel=x[:,22:182],cam=x[:,182:])
    cols = ('raw','smooth','partial','reduced','detail','envelope','source','half','aux','mel','cam')
    extra = ('original_cam','vocoder_cam','flat_cam','fixed_cam','vocoder_source','flat_source','fixed_source')
    totals = {}
    stress = {}
    count = np.zeros(260)
    for r,k,tr,te in partitions(folds):
        count[te] += 1
        z = {name:kernel(np.vstack([f[name],c[name]]),tr) for name in cols}
        z['043'] = (z['aux']+z['mel']+z['cam'])/3
        z['split'] = (z['source']+z['cam'])/2
        for key in ('raw','smooth','partial','reduced','source','detail','half','envelope'):
            z['043+'+key] = .75*z['043']+.25*z[key]
        for name in extra:
            z[name] = kernel(f[name],tr)
        for key in ('vocoder','flat','fixed'):
            z[key+'_pair'] = .5*(z[key+'_source']+z[key+'_cam'])
            z[key+'_plus'] = .75*z['043'][:260,:260]+.25*z[key+'_cam']
        w = weights(y[tr//2],long[tr//2])
        for key,a in z.items():
            idx = np.r_[te,np.arange(260,len(a))]
            p = ridge(a,tr,idx,y[tr//2],w)[:,0]
            totals.setdefault(key,np.zeros(260))[te] += p[:len(te)]
            if len(a)>260:
                stress.setdefault(key,np.zeros(370))[:] += p[len(te):]
    assert np.all(count==10)
    pred = {key:v/count for key,v in totals.items()}
    with np.load(OLD/'low-10/scores.npz') as data:
        gap = abs(pred['043']-data['acoustic-0'][:260]).max()
        print('0.4.3 reproduction max difference',gap)
        assert gap < 1.e-5
    report('kernels',pred,y,long)
    controls = pd.DataFrame([dict(model=k,**shifts(v/50)) for k,v in stress.items()])
    controls.to_csv(ROOT/'kernel-controls.csv',index=False)
    np.savez(ROOT/'kernel-controls.npz',**{k:v/50 for k,v in stress.items()})
    print(controls[['model','words','medium','close','pops','low','high']].to_string(index=False))
    for label in ('frames','vocoder_f0','flat_f0','fixed_f0'):
        print(label,np.median(f[label][::2],axis=0))


if __name__=='__main__':
    run()
