"""Calibrate only on inner held-out speakers, then audit on the untouched outer fold."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.special import ndtr, softmax
from scipy.optimize import minimize_scalar
from common import ROOT, BANDS, LABELS, speech, kernel, ridge, weights, report

CUTS = [.50,.60,.70,.80,.90]
BINS = ['below 50','50-59','60-69','70-79','80-89','90+']


def gaussian(fit,y,query):
    # Model the listener mean, including variation between speakers with
    # similar predicted weight. Regression shrinkage is learned in the inner loop.
    slope,bias = np.polyfit(fit,y,1)
    sigma = max(.01,np.sqrt(np.mean((slope*fit+bias-y)**2)))
    cdf = ndtr((np.array(BANDS)[None,:]-(slope*query+bias)[:,None])/sigma)
    return np.diff(np.column_stack([np.zeros(len(query)),cdf,np.ones(len(query))]),axis=1)


def temperature(z,y):
    def nll(logt):
        p = softmax(z/np.exp(logt),axis=1)
        return -np.log(p[np.arange(len(y)),y].clip(1.e-10)).mean()
    return np.exp(minimize_scalar(nll,bounds=(-2.,3.),method='bounded').x)


def nested_kernel(f,y,long,group):
    out = {k:np.full(260,np.nan) for k in ('043','044','flat')}
    inner = {k:np.full((5,260),np.nan) for k in out}
    for key in [(i,) for i in range(5)]+list(combinations(range(5),2)):
        tr = np.flatnonzero(~np.isin(group,key))
        te = np.flatnonzero(np.isin(group,key))
        k = sum(kernel(f[n],tr) for n in ('aux','mel','cam'))/3
        e = kernel(f['source'],tr)
        z = kernel(f['flat_cam'],tr)
        w = weights(y[tr],long[tr])
        for method,a in [('043',k),('044',.75*k+.25*e),('flat',.6*k+.2*e+.2*z)]:
            v = ridge(a,tr,te,y[tr],w)[:,0]
            if len(key)==1:
                out[method][te] = v
            else:
                for i in key:
                    held = group[te]!=i
                    inner[method][i,te[held]] = v[held]
    return {k:(out[k],inner[k]) for k in out}


def intervals(ok,n):
    z = 1.96
    center = (ok+.5*z*z)/(n+z*z)
    span = z*np.sqrt(ok*(n-ok)/n+z*z/4)/(n+z*z)
    return center-span,center+span


def audit(y,probs,scores,prefix=""):
    rows,bins,by_class = [],[],[]
    truth = np.digitize(y,BANDS)
    targets = np.eye(3)[truth]
    for label,q in probs.items():
        assert q.shape==(260,3) and np.isfinite(q).all() and (q>=0).all() and np.allclose(q.sum(1),1)
        for mic in range(2):
            p = q[mic::2]
            # For score models the reported range follows fixed cutoffs. The
            # probability refers to that exact range, even if another is likelier.
            zone = np.digitize(scores[label][mic::2],BANDS) if label in scores else p.argmax(1)
            conf = p[np.arange(len(y)),zone]
            right = zone==truth
            bucket = np.digitize(conf,CUTS)
            ece = 0.
            for j,name in enumerate(BINS):
                use = bucket==j
                if not use.any():
                    continue
                total = use.sum()
                hit = right[use].sum()
                lo,hi = intervals(hit,total)
                ece += abs(conf[use].sum()-hit)/len(y)
                bins.append(dict(model=label,mic=mic,band=name,n=total,confidence=conf[use].mean(),
                                 right=hit,observed=hit/total,lo=lo,hi=hi))
            for j,name in enumerate(LABELS):
                use = zone==j
                by_class.append(dict(model=label,mic=mic,band=name,n=use.sum(),
                                     confidence=conf[use].mean() if use.any() else np.nan,
                                     right=right[use].sum(),above90=(use&(conf>=.90)).sum()))
            rows.append(dict(model=label,mic=mic,right=right.sum(),confidence=conf.mean(),
                             ece=ece,brier=((p-targets)**2).sum(1).mean(),
                             nll=-np.log(p[np.arange(len(y)),truth].clip(1.e-10)).mean(),
                             light=right[truth==0].sum(),false_light=((truth!=0)&(zone==0)).sum(),
                             opposite=(abs(zone-truth)==2).sum(),above90=(conf>=.90).sum()))
    for name,data in [('probability',rows),('bins',bins),('by-class',by_class)]:
        df = pd.DataFrame(data)
        df.to_csv(ROOT/(prefix+name+'.csv'),index=False,float_format='%.6f')
        if name=='probability':
            print(df[df.mic==0].round(3).to_string(index=False))
    np.savez(ROOT/(prefix+'probabilities.npz'),**probs)


def main():
    f,y,g,long,folds = speech()
    group = folds.repeat(2)
    w = y.repeat(2)
    truth = np.digitize(w,BANDS)
    estimates = nested_kernel(f,w,long.repeat(2),group)
    probs = {'prior':np.zeros((260,3))}
    scores = {}
    for k in range(5):
        probs['prior'][group==k] = np.bincount(truth[group!=k],minlength=3)/(group!=k).sum()
    for name in ('raw','smooth','reduced','source','ps_reduced','ps_source','combined','filtered_flat'):
        with np.load(ROOT/'nets'/(name+'.npz')) as file:
            z,inner = file['full'],file['inner']
        estimates[name] = z[:,3],inner[:,:,3]
        probs[name+'-logits'] = softmax(z[:,:3],axis=1)
        q = np.zeros((260,3))
        for k in range(5):
            tr,te = group!=k,group==k
            assert np.isnan(inner[k,te]).all() and np.isfinite(inner[k,tr]).all()
            t = temperature(inner[k,tr,:3],truth[tr])
            q[te] = softmax(z[te,:3]/t,axis=1)
        probs[name+'-temp'] = q
    def blend(a,b):
        return tuple(.5*(p+q) for p,q in zip(estimates[a],estimates[b]))
    estimates['043+reduced'] = blend('043','reduced')
    estimates['043+ps'] = blend('043','ps_reduced')
    estimates['044+ps'] = blend('044','ps_reduced')
    estimates['flat+ps'] = blend('flat','ps_reduced')
    for name,(score,inner) in estimates.items():
        p = np.zeros((len(w),3))
        for k in range(5):
            tr,te = group!=k,group==k
            assert np.isnan(inner[k,te]).all() and np.isfinite(inner[k,tr]).all()
            p[te] = gaussian(inner[k,tr],w[tr],score[te])
        probs[name] = p
        scores[name] = score
    report('same-split',scores,y,long)
    audit(y,probs,scores)


if __name__=='__main__':
    main()
