"""Repeated nested weight experiments against the previous blend, with listener disagreement."""
import time
import numpy as np
import pandas as pd
from scipy.special import ndtr
import torch
from sklearn.linear_model import LogisticRegression,Ridge
from sklearn.metrics import roc_auc_score
from common import speech,kernel,ridge
from networks import fit,select,SINGLE,PAIRS
from assess import metrics,weight_info
from grid import ROOT,OUT,inputs,save,BANDS
from classical import masks,pack

METHODS = ['043','harmonics','044','combined','flat','zero_pitch','wavlm','equal',
           'robust','emphasis','light','ordinal','density','multi','waveform']


def kernels(f,tr):
    parts = {k:kernel(x,tr) for k,x in f.items()}
    old = (parts['aux']+parts['mel']+parts['cam'])/3
    source = (parts['reduced']+parts['original']+parts['flattened'])/3
    shape = (parts['shifted']+parts['fixed'])/2
    broad = (parts['early']+parts['audio'])/2
    return dict(base=old,combined=.65*old+.35*source,flat=.5*old+.25*parts['flat_cam']+.25*source,
                zero_pitch=.6*old+.4*shape,wavlm=.6*old+.2*broad+.2*source,
                multi=.4*old+.2*parts['flat_cam']+.2*broad+.2*source,
                waveform=(source+parts['flat_cam']+parts['original_cam'])/3)


def closed_form(f,y,votes,long,tr):
    # All weights, sample densities, rater scores and normalizers use training speakers.
    tr = np.flatnonzero(tr)
    y0 = y[tr]
    zone = np.digitize(y0,BANDS)
    w = len(tr)/(3*np.bincount(zone)[zone])
    lw = np.where(long[tr],1.,.8)
    K = kernels(f,tr)
    def score(a,values=y0,sw=w,amount=1.5):
        h = sw*lw
        p = ridge(a,tr,np.arange(len(y)),values,h/h.mean(),amount)
        return p[:,0] if values.ndim==1 else p
    values = {'043':score(K['base'])}
    for key in ['combined','flat','zero_pitch','wavlm','multi','waveform']:
        values[key] = score(K[key])
    spread = votes[tr].std(1)
    values['equal'] = score(K['combined'],sw=np.ones_like(w))
    values['robust'] = score(K['combined'],sw=w/(1+spread**2))
    values['emphasis'] = score(K['combined'],sw=w**1.8)
    values['light'] = score(K['combined'],sw=w*np.where(zone==0,2.,1.))
    vectors = np.eye(3)[zone]
    ordinal = score(K['combined'],vectors)
    means = np.array([y0[zone==k].mean() for k in range(3)])
    values['ordinal'] = ordinal@means
    # Kernel-distance weighting for speakers in crowded regions of the acoustic space.
    gram = K['combined'][np.ix_(tr,tr)]
    d = np.diag(gram)
    density = np.exp(gram-.5*(d[None,:]+d[:,None])).mean(1)
    values['density'] = score(K['combined'],sw=w/np.maximum(density.reshape(-1,2).mean(1).repeat(2),.05))
    return values


def repeated():
    torch.set_num_threads(1)
    features,y,_,long,group = speech()
    votes = 8.-pd.read_csv(OUT/'vi.tsv',sep='\t')['thick-thin'].str.split('-',expand=True).astype(float).values
    x,truth = inputs('weight')
    assert np.allclose(votes.mean(1),truth) and np.allclose(truth,1+6*y)
    f = {k:features[k] for k in ['aux','mel','cam','reduced','flat_cam','original_cam']}
    matrix = np.load(OUT/'weight043/matrix.npz')['x'][:260].astype(float)
    f['early'],f['audio'] = np.split(matrix[:,374:],2,axis=1)
    # Choose the same two formant-reduced views for each pitch treatment.
    for i,name in enumerate(['original','flattened','shifted','fixed']):
        f[name] = x[:,:,[i*72+62,i*72+69]].reshape(260,-1).astype(float)
    rng = np.random.default_rng(43300)
    start = time.monotonic()
    for r in range(10):
        g = (group if r==0 else rng.permutation(np.arange(130)%5)).repeat(2)
        dest = ROOT/'fusion'/f'{r}.npz'
        if dest.exists():
            continue
        train = masks(g)
        assert np.array_equal(train[:,::2],train[:,1::2])
        fitted = [closed_form(f,truth.repeat(2),votes.repeat(2,axis=0),long.repeat(2),tr) for tr in train]
        out = {k:pack([v[k] for v in fitted],g) for k in fitted[0]}
        # Refit the small 0.4.4 branch with the exact five seeds and losses.
        # CPU and CUDA draw different dropout masks even with the same base seed.
        raw = fit(f['reduced'],y.repeat(2),long.repeat(2),train,'cpu')
        full,inner = select(raw,g,SINGLE+PAIRS)
        out['harmonics'] = 1+6*np.vstack([full[:,3],inner[:,:,3]])
        out['044'] = .5*(out['043']+out['harmonics'])
        assert set(out)==set(METHODS)
        save(dest,group=g,**out)
        print(r,round(time.monotonic()-start,1),flush=True)


def stack(internal,held,y):
    # These are all out-of-fold predictions on development speakers.
    x = internal.T.astype(float)
    z = held.T.astype(float)
    ix = METHODS.index('044')
    mean = x.mean(0)
    sd = x.std(0).clip(.05)
    a,b = (x-mean)/sd,(z-mean)/sd
    labels = np.digitize(y,BANDS)
    raw = z[:,ix]
    err = y-x[:,ix]
    s = np.sqrt(np.mean(err**2))
    gaussian = ndtr((np.array(BANDS)[None]-raw[:,None])/s)
    probs = {'gaussian':np.diff(np.c_[np.zeros(len(b)),gaussian,np.ones(len(b))],axis=1)}
    values = {'mean':z.mean(1)}
    for penalty in [None,'balanced']:
        model = LogisticRegression(C=.018,class_weight=penalty,max_iter=400)
        p = model.fit(a,labels).predict_proba(b)
        key = 'logit' if penalty is None else 'balanced'
        probs[key] = p
        values[key] = p@np.array([y[labels==k].mean() for k in range(3)])
        values[key+'_class'] = np.array([3.,4.,5.])[p.argmax(1)]
    values['residual_correction'] = raw+Ridge(alpha=150.).fit(a,err).predict(b)
    values['rank_expanded'] = 4+(raw-4)*1.25
    # Tune two thresholds within the outer fold, counting both false light
    # and missed light. No evaluation-speaker ratings enter these decisions.
    lo,hi = np.meshgrid(np.arange(3.2,3.91,.05),np.arange(4.15,5.01,.05))
    pred = (x[None,:,ix]>=lo.reshape(-1,1)).astype(int)+(x[None,:,ix]>=hi.reshape(-1,1))
    miss = abs(pred-labels)
    cost = miss.mean(1)+2*(miss>1).mean(1)+np.mean([miss[:,labels==j].mean(1) for j in range(3)],0)
    cost += .25*((lo.ravel()-3.4)**2+(hi.ravel()-4.6)**2)
    j = cost.argmin()
    values['learned_cutoffs'] = np.interp(raw,[1,lo.ravel()[j],hi.ravel()[j],7],[1,3.4,4.6,7])
    # Confidence of correctness, and a distinct expected absolute error estimate.
    def cues(v):
        main = v[:,ix]
        return np.c_[v.std(1),v.max(1)-v.min(1),main,abs(main-4),
                     np.minimum(abs(main-3.4),abs(main-4.6)),np.eye(3)[np.digitize(main,BANDS)],
                     abs(v[:,0]-v[:,1]),abs(v[:,4]-v[:,5])]
    c,d = cues(x),cues(z)
    d = (d-c.mean(0))/c.std(0).clip(.02)
    c = (c-c.mean(0))/c.std(0).clip(.02)
    right = (np.digitize(x[:,ix],BANDS)==labels)
    reliability = LogisticRegression(C=.08).fit(c,right).predict_proba(d)[:,1]
    expected = Ridge(alpha=100.).fit(c,abs(err)).predict(d)
    return values,probs,reliability,expected


def evaluate():
    _,y = inputs('weight')
    actual = y.repeat(2)
    preds,prob,confidence = {},{},{}
    for r in range(10):
        with np.load(ROOT/'fusion'/f'{r}.npz') as raw:
            score = np.array([raw[name] for name in METHODS])
            g = raw['group']
        for k in range(5):
            tr,te = (g!=k),(g==k)
            v = score[:,0][:,te]
            fields,pr,rel,expected = stack(score[:,k+1][:,tr],v,actual[tr])
            fields.update(zip(METHODS,v))
            for name,p in fields.items():
                preds.setdefault(name,np.zeros(260))[te] += p*.1
            for name,p in pr.items():
                prob.setdefault(name,np.zeros((260,3)))[te] += p*.1
            for name,p in [('reliability',rel),('expected_error',expected),('agreement',-v.std(0))]:
                confidence.setdefault(name,np.zeros(260))[te] += p*.1
    assert np.allclose(preds['043'],1+6*np.load(OUT/'weight044/repeated.npz')['043'],atol=2.e-5)
    for name,p in prob.items():
        confidence[name] = p[np.arange(260),np.digitize(preds['044'],BANDS)]
        preds[name+'_decision'] = np.array([3.,4.,5.])[p.argmax(1)]
    for name in ['combined','multi','flat','waveform','light','emphasis']:
        preds[name+'_blend'] = .5*(preds[name]+preds['harmonics'])
    result = metrics(np.stack(list(preds.values())).reshape(-1,130,2),y,'weight')
    result.insert(0,'method',list(preds))
    result.to_csv(ROOT/'fusion.csv',index=False)
    save(ROOT/'fusion.npz',**preds)
    save(ROOT/'fusion-confidence.npz',**confidence)
    rows = []
    for mic in range(2):
        hit = np.digitize(preds['044'][mic::2],BANDS)==np.digitize(y,BANDS)
        for name,c in confidence.items():
            b = c[mic::2]*(-1 if name=='expected_error' else 1)
            rows.append(dict(method=name,mic=mic,auc=roc_auc_score(hit,b),
                             top_half=hit[np.argsort(-b)[:65]].sum(),top25=hit[np.argsort(-b)[:25]].sum()))
    pd.DataFrame(rows).to_csv(ROOT/'fusion-confidence.csv',index=False)
    print(result[['method','o_correct','s_correct','o_rare','s_rare','o_light','s_light',
                  'o_false_light','s_false_light','o_mae','s_mae']].round(3).to_string(index=False))


if __name__=='__main__':
    repeated()
    evaluate()
