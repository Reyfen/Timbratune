"""Audit direction policies on matching intended steps, judged songs and control signals."""
from itertools import combinations
import numpy as np
import pandas as pd
from grid import ROOT,OUT
from portable import predict as specialists
from common import speech,kernel,weights
from accuracy import design
from train043.direction import supported
from teachers import CHANGES,RUN
from opposed import indicators,laplacian,predict

OLD = OUT/'weight043'


def decisions(assisted,prior,pair,rule):
    z = .75*assisted+.25*pair
    agreement = (assisted*pair>0)
    minimum = abs(z)>=.20
    harmonic = (rule*z>0)
    return dict(previous=(prior,assisted),always=(np.ones_like(prior),z),
                minimum=(minimum,z),paired=(minimum&agreement,z),
                harmonic=(minimum&harmonic,z),both=(minimum&agreement&harmonic,z),
                previous_pair=(prior&agreement,z),previous_rule=(prior&harmonic,z),
                previous_both=(prior&agreement&harmonic,z))


def teacher():
    with np.load(ROOT/'teachers.npz') as data,np.load(ROOT/'vvd/trials.npz') as raw:
        result = decisions(data['assisted'],raw['advise'].reshape(36,2).astype(bool),data['pair'],data['rule'])
    rows = []
    for name,(use,z) in result.items():
        for j in range(2):
            for change in ['weight','resonance','pitch']:
                ix = np.tile(CHANGES,6)==change
                rows.append(dict(method=name,mic=j,change=change,n=ix.sum(),issued=use[ix,j].sum(),
                                 heavier=((z[ix,j]>0)&use[ix,j]).sum()))
    return pd.DataFrame(rows)


def singing():
    d = design()
    a = 2*(6*d.person+d.song1-1).to_numpy()
    b = 2*(6*d.person+d.song2-1).to_numpy()
    gap = d.gap.to_numpy()
    available = abs(gap)>1.e-6
    large = abs(gap)>=1.
    x = np.stack([np.load(ROOT/f'songs/{i}.npz')['weight'] for i in range(1,7)])
    feat = x.reshape(6,22,2,288,-1).transpose(1,0,2,3,4).reshape(264,288,-1)
    estimate = specialists('weight',feat)['rule']
    rule = np.column_stack([estimate[a+c]-estimate[b+c] for c in range(2)])
    with np.load(ROOT/'song-transfer.npz') as raw,np.load(OLD/'cross/changes.npz') as src:
        data = lambda key: np.column_stack([src[key+'-'+p] for p in ['clean','medium']])
        h,n,c = data('041'),(data('richer')+data('recheck'))/2,data('full-conv')
        np.testing.assert_allclose((h+n)/2,raw['043'],atol=.00001)
        result = decisions(raw['043'],supported(h,n,c),raw['acoustic_all'],rule)
    rows = []
    for name,(use,z) in result.items():
        for j in range(2):
            right = z[:,j]*gap>0
            active = available&use[:,j]
            rows.append(dict(method=name,mic=j,n=available.sum(),issued=active.sum(),
                             correct=right[active].sum(),wrong=(~right[active]).sum(),
                             large=(active&large).sum(),large_wrong=(active&large&~right).sum()))
    return pd.DataFrame(rows)


def delta(v):
    x = v.reshape(37,10)
    return (x[:,1:]-x[:,[0,0,0,0,0,5,5,0,0]]).ravel()


def controls():
    f,y,_,long,_ = speech()
    tr,te = np.arange(260),np.arange(260,630)
    stress = np.load(OLD/'matrix.npz')['stress']
    extra = [stress[:,:22],stress[:,22:182],stress[:,182:374]]
    G = sum(kernel(np.vstack([f[k],v]),tr) for k,v in zip(['aux','mel','cam'],extra))/3
    w = weights(y.repeat(2),long.repeat(2))
    S = np.diag(w+2.)
    S[tr,tr^1] = -2.
    a,b = np.array(list(combinations(range(130),2))).T
    S += 4*laplacian(130,a,b,abs(y[a]-y[b])*6>=1.-1.e-6)
    pair = delta(predict(G,S,1+6*y.repeat(2),tr,te))
    rule = delta(np.load(ROOT/'stress.npz')['weight_rule'])
    stress = pd.read_csv(OLD/'controls/guard-pairs.csv')
    h,n = stress.hybrid.to_numpy(),stress.neural.to_numpy()
    pooled = []
    for path in (OLD/RUN/'conv').glob('r*-*-*/stress.npz'):
        with np.load(path) as raw:
            pooled.append(raw['prediction'])
    assert len(pooled)==80
    prior = supported(h,n,9*delta(np.mean(pooled,0)))
    result = decisions((h+n)/2,prior,pair,rule)
    return pd.DataFrame({k:u for k,(u,z) in result.items()}).groupby(stress.case).sum()


def main():
    a,b,c = teacher(),singing(),controls()
    a.to_csv(ROOT/'direction-teachers.csv',index=False)
    b.to_csv(ROOT/'direction-songs.csv',index=False)
    c.to_csv(ROOT/'direction-controls.csv')
    print(a.pivot(index='method',columns=['mic','change'],values='issued').to_string())
    print(b.to_string(index=False))
    print(c.to_string())


if __name__=='__main__':
    main()
