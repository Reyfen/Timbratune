"""Forward inversion and direct regression with either supplied or predicted impressions."""
import numpy as np
import pandas as pd
from common import ROOT, speech, kernel, ridge, report, partitions


def fit_linear(z, val, target):
    coeff = np.linalg.lstsq(np.c_[np.ones(len(z)),z],target,rcond=None)[0]
    return np.c_[np.ones(len(val)),val] @ coeff


def invert(ps,w,g,tr,te,observed,power=False):
    # W and G on positive 1..7 scales. Include an intercept or a scale multiplier.
    trans = np.log if power else np.asarray
    x = trans(ps)
    z = trans(w*6+1)
    mat = np.c_[np.ones(len(tr)),x[tr],z[tr]]
    coef = np.linalg.lstsq(mat,trans(g[tr]),rcond=None)[0]
    if abs(coef[-1])<1.e-6:
        raise ArithmeticError('Unidentifiable weight coefficient')
    remainder = trans(observed) - np.c_[np.ones(len(te)),x[te]] @ coef[:-1]
    result = remainder/coef[-1]
    if power:
        result = np.exp(np.clip(result,-10,10))
    return (np.clip(result,1,7)-1)/6, coef[-1], int(((result<1)|(result>7)).sum())


def estimate(z,g,tr,te):
    # The second stage only ever sees predictions made with the speaker excluded.
    return ridge(kernel(z,tr),tr,te,g[tr],np.ones(len(tr)))[:,0].clip(1,7)


def cross_g(z,g,tr,te,folds):
    v = np.full(len(g),np.nan)
    v[te] = estimate(z,g,tr,te)
    for k in np.unique(folds[tr//2]):
        valid = folds[tr//2]==k
        a,b = tr[~valid],tr[valid]
        assert not np.intersect1d(a//2,np.r_[b,te]//2).size
        v[b] = estimate(z,g,a,b)
    assert np.isfinite(v).all()
    return v


def main():
    f,y,impression,long,folds = speech()
    w = y.repeat(2)
    g = impression.repeat(2)
    ps = f['ps']
    preds, g_pred, scales = {}, {}, []
    # The same five outer speaker folds as the probability model.
    for r,k,tr,te in partitions(folds,1):
        for label,x in [('pitch',ps[:,:1]), ('size',ps[:,1:]), ('PS',ps),
                        ('human_G',g[:,None]), ('human_GPS',np.c_[g,ps])]:
            preds.setdefault(label,np.zeros(260))[te] = fit_linear(x[tr],x[te],w[tr]).clip(0,1)
        for label in ('human','original','vocoder','flat','fixed'):
            a = g if label=='human' else cross_g(f[label+'_cam'],g,tr,te,folds)
            g_pred.setdefault(label,np.zeros(260))[te] = a[te]
            if label!='human':
                np.save(ROOT/f'g-{label}-{k}.npy',a)
            for power in (False,True):
                value,weight,invalid = invert(ps,w,g,tr,te,a[te],power)
                name = label+('_power' if power else '_sum')
                preds.setdefault(name,np.zeros(260))[te] = value
                scales.append(dict(model=name,fold=k,coefficient=weight,clipped=invalid))
            x = np.c_[ps,a]
            for key,feat in [('direct',x),('log',np.log(x))]:
                preds.setdefault(label+'_'+key,np.zeros(260))[te] = fit_linear(feat[tr],feat[te],w[tr]).clip(0,1)
            # Combining a source vector with the three hypothesized cues.
            mat = .5*(kernel(f['source'],tr)+kernel(x,tr))
            preds.setdefault(label+'_source',np.zeros(260))[te] = ridge(
                mat,tr,te,w[tr],np.ones(len(tr)))[:,0].clip(0,1)
    coef = pd.DataFrame(scales)
    coef.to_csv(ROOT/'coefficients.csv',index=False)
    print(coef.groupby('model').agg({'coefficient':['min','max'],'clipped':'sum'}))
    report('formula',preds,y,long)
    for label,v in g_pred.items():
        print('G mean absolute error',label,abs(v-g).reshape(-1,2).mean(0))
    print('Correlation of impression with weight and pitch',
          np.corrcoef(impression,y)[0,1],np.corrcoef(impression,np.log(ps[::2,0]))[0,1])


if __name__=='__main__':
    main()
