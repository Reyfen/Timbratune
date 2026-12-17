"""Evaluate shortcuts and conflict training on same-singer changes, with no song training."""
from itertools import combinations
import numpy as np
import pandas as pd
from common import features,speech,kernel,weights
from grid import ROOT,PRIOR,OUT,inputs,save
from opposed import indicators,laplacian,predict
from accuracy import design


def main():
    pairs = design()
    a = 2*(6*pairs.person+pairs.song1-1).to_numpy()
    b = 2*(6*pairs.person+pairs.song2-1).to_numpy()
    x = np.stack([np.load(ROOT/f'songs/{i}.npz')['weight'] for i in range(1,7)])
    songs = x.reshape(6,22,2,288,-1).transpose(1,0,2,3,4).reshape(264,288,-1)
    f,y,_,long,_ = speech()
    previous = features('sing')
    old = np.load(OUT/'weight043/song-acoustics.npy').astype(float)
    assert np.corrcoef(previous['frames'][:,1],2**old[:,0])[0,1]>.98
    for name,z in zip(['aux','mel','cam','detail'],[old[:,:22],old[:,22:182],old[:,182:],previous['detail']]):
        f[name] = np.vstack([f[name],z])
    x,_ = inputs('weight')
    for key,i in [('own',1),('shift',2)]:
        f[key] = np.vstack([z[:,[i*72+62,i*72+69]].reshape(len(z),-1)
                            for z in [x.reshape(260,288,-1),songs]]).astype(float)
    tr = np.arange(260)
    te = np.arange(260,524)
    ref = []
    for i in range(130):
        with np.load(PRIOR/f'libri/{i}.npz') as raw:
            ref.append([raw['pitch'][0,0],raw['dsp'][0,1]])
    p,s = np.array(ref).T
    l,r = np.array(list(combinations(range(130),2))).T
    cases = indicators(1+6*y,p,s,l,r)
    parts = {k:kernel(f[k],tr) for k in ['aux','cam','mel','detail','own','shift']}
    base = (parts['aux']+parts['cam']+parts['mel'])/3
    contrast = .3*base+.35*parts['detail']+.2*parts['own']+.15*parts['shift']
    w = weights(y.repeat(2),long.repeat(2))
    S = np.diag(w+2.)
    S[tr,tr^1] = -2.
    prior = np.load(OUT/'weight044/paired.npz')['043']
    methods = {'043':prior}
    for view,K in [('acoustic',base),('contrast',contrast)]:
        for label in ['regular','either','both','matched','all']:
            L = S if label=='regular' else S+4*laplacian(130,l,r,cases[label])
            v = predict(K,L,1+6*y.repeat(2),tr,te)
            diff = np.c_[v[a]-v[b],v[a+1]-v[b+1]]
            methods[view+'_'+label] = diff
            methods[view+'_'+label+'_blend'] = .75*prior+.25*diff
    gap = pairs.gap.values
    large = abs(gap)>=1
    oppose = large & (gap*pairs.st.values>0)
    valid = abs(gap)>1.e-6
    rows = []
    for name,p in methods.items():
        for j in range(2):
            ok = p[:,j]*gap>0
            rows.append(dict(method=name,mic=j,correct=ok[valid].sum(),reversed=(~ok[large]).sum(),
                             opposed=ok[oppose].sum()))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/'song-transfer.csv',index=False)
    save(ROOT/'song-transfer.npz',**methods)
    print(result.pivot(index='method',columns='mic',values=['correct','reversed','opposed']).to_string())


if __name__=='__main__':
    main()
