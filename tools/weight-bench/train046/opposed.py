"""Fit pair losses for training cases in which size or pitch fails to predict weight."""
from itertools import combinations
import numpy as np
import pandas as pd
from common import speech,kernel,weights
from grid import ROOT,PRIOR,BANDS,inputs,save
from assess import metrics

CASES = ['pitch','size','both','either','matched','all']
COSTS = [.25,1.,4.,16.]


def indicators(y,p,s,a,b):
    gap = y[a]-y[b]
    pdiff,sdiff = 12*(p[a]-p[b]),s[a]-s[b]
    large = abs(gap)>=1.-1.e-6
    pitch = (abs(pdiff)>2)&(gap*pdiff>0)
    size = (abs(sdiff)>.05)&(gap*sdiff<0)
    same = (abs(pdiff)<=2)&(abs(sdiff)<.05)
    return dict(pitch=large&pitch,size=large&size,both=large&size&pitch,
                either=large&(pitch|size),matched=large&same,all=large)


def laplacian(n,a,b,keep):
    # Compare differences of two speaker averages over both microphone paths.
    # This changes the training loss only. No test-time information about
    # whether the listener disagrees with a shortcut ever enters inference.
    lap = np.zeros((n,n))
    lap[a[keep],b[keep]] = -1
    lap += lap.T
    lap[np.diag_indices(n)] = -lap.sum(0)
    return np.kron(lap*n/max(keep.sum(),1),np.ones((2,2))*.25)


def predict(K,S,y,tr,te):
    # Kernel regression with an unpenalized intercept and full sample precision S.
    lhs = S@K[np.ix_(tr,tr)]
    lhs[np.diag_indices(len(tr))] += 1.5
    rhs = S@np.column_stack([y[tr],np.ones(len(tr))])
    coef = np.linalg.solve(lhs,rhs)
    offset = coef[:,0].sum()/coef[:,1].sum()
    return offset+K[np.ix_(te,tr)]@(coef[:,0]-offset*coef[:,1])


def main():
    f,y,_,long,g = speech()
    y = 1+6*y
    xx,_ = inputs('weight')
    for key,i in [('own',1),('shift',2)]:
        f[key] = xx[:,:,[i*72+62,i*72+69]].reshape(260,-1).astype(float)
    ref = []
    for i in range(len(y)):
        with np.load(PRIOR/f'libri/{i}.npz') as raw:
            ref.append([raw['pitch'][0,0],raw['dsp'][0,1]])
    p,s = np.array(ref).T
    a,b = np.array(list(combinations(range(len(y)),2))).T
    seen = np.zeros(len(a))
    curves,pairs = {},{}
    for r in range(10):
        with np.load(ROOT/f'fusion/{r}.npz') as z:
            group = z['group']
            harmonics = z['harmonics'][0]
            prev = z['044'][0]
        scores = {'044_cpu':prev}
        for k in range(5):
            tr,te = np.flatnonzero(group!=k),np.flatnonzero(group==k)
            parts = {key:kernel(f[key],tr) for key in ['aux','cam','mel','flat_cam','detail','own','shift']}
            base = (parts['aux']+parts['cam']+parts['mel'])/3
            views = {'acoustic':base,'flattened':.5*base+.3*parts['flat_cam']+.2*parts['own'],
                     'contrast':.3*base+.35*parts['detail']+.2*parts['own']+.15*parts['shift']}
            w = weights((y[tr//2]-1)/6,long[tr//2])
            S = np.diag(w+2.)
            S[np.arange(len(tr)),np.arange(len(tr))^1] = -2.
            ids = tr[::2]//2
            left,right = np.array(list(combinations(range(len(ids)),2))).T
            masks = indicators(y[ids],p[ids],s[ids],left,right)
            loss = {f'{name}_{penalty}':S+penalty*laplacian(len(ids),left,right,mask)
                    for name,mask in masks.items() for penalty in COSTS}
            for view,K in views.items():
                for label,A in dict(reference=S,**loss).items():
                    value = predict(K,A,y.repeat(2),tr,te)
                    scores.setdefault(view+'_'+label,np.zeros(len(group)))[te] = value
        together = group[::2][a]==group[::2][b]
        seen += together
        for key,x in list(scores.items()):
            if key!='044_cpu':
                scores[key+'_blend'] = .5*(x+harmonics)
        np.testing.assert_allclose(scores['acoustic_reference']*.5+harmonics*.5,prev,atol=.00005)
        for key,score in scores.items():
            value = score.reshape(-1,2)
            curves.setdefault(key,np.zeros_like(value))[:] += value/10.
            pairs.setdefault(key,np.zeros((len(a),2)))[together] += (value[a]-value[b])[together]
        print('partition',r,flush=True)
    table = metrics(np.stack(list(curves.values())),y,'weight')
    table.insert(0,'method',list(curves))
    delta = (y[a]-y[b])[:,None]
    right = np.stack(list(pairs.values()))*delta>0
    for name,use in indicators(y,p,s,a,b).items():
        ok = use&(seen>0)
        print(name,ok.sum(),len(set(a[ok])|set(b[ok])))
        table['o_pair_'+name],table['s_pair_'+name] = right[:,ok].sum(1).T
    table.to_csv(ROOT/'opposed.csv',index=False)
    save(ROOT/'opposed.npz',**curves)
    cols = ['method','o_correct','s_correct','o_light','s_light','o_false_light','s_false_light',
            'o_rare','s_rare','o_pair_both','s_pair_both','o_pair_matched','s_pair_matched','o_mae']
    show = table[table.method.str.contains('044_cpu|_both_4.0|_matched_4.0|_either_4.0')]
    print(show[cols].round(3).to_string(index=False),flush=True)


if __name__=='__main__':
    main()
