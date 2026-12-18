"""Apply held-out absolute estimates to ten fixed channel variants of every panel recording."""
import numpy as np
import pandas as pd
from paths411 import DEST,NAMES,CUES,KEEP,population
from hybrid049 import read
from combined49 import model,adjusted,mix
from time49 import OLD,read as cache
import correct049 as cancel
import nuisance410 as prev
from protect410 import bounded,GUARD
from drift410 import CANCEL,PITCH,BOTH
from adaptive411 import panel,ROOT,PREV
import absolute411 as current
from audit411 import dev,estimates,HARM
import cue411 as harm
from freeze import verify


def archive():
    files = [cache(DEST/f'{i}.npz') for i in KEEP]
    assert [a['key'].item() for a in files]==list(population('weight').key.iloc[KEEP])
    assert all(list(a['names'])==NAMES for a in files)
    return np.stack([a['pulse'] for a in files]),np.stack([a['cues'] for a in files])


def scores(pulse,d):
    x,_ = panel()
    z = np.concatenate([d['x'][:,:10],pulse],axis=-1)
    np.testing.assert_allclose(z[:,:2],x[:,:2],atol=2.e-5)
    y = d['y']
    stack = cache(OLD/'stack.npz')
    anchors = cache(PREV/'anchors.npz')
    np.testing.assert_array_equal(stack['blocks'],d['blocks'])
    np.testing.assert_array_equal(anchors['blocks'],d['blocks'])
    keys = [k.split('_')[0] for k in estimates()]
    base,delta,mic,first,second = np.full((5,10,len(y),10),np.nan)
    cue_models = {}
    all_x = cancel.basis(d['x'],cancel.legacy('dev',d))
    for r,group in enumerate(d['blocks']):
        for k in range(5):
            test = group==k
            inner = stack['inner'][r,k,~test].mean(-1,dtype=float)
            outer = stack['outer'][r,test,:10]
            v = z[test]
            fit = model(x[~test,:,530:],x[~test,:,0],y[~test,None]-inner)
            raw = adjusted(v[...,530:],v[...,0],outer.mean(-1,dtype=float),fit)
            base[r,test] = mix(raw,outer[...,2],d['seconds'][test,None])
            params = cancel.fit(all_x[~test],y[~test],inner)
            mic[r,test] = cancel.apply(v[...,:530],{CANCEL:params[CANCEL]})[CANCEL][...,1].clip(-.3,.3)
            args = x[~test],y[~test],anchors['p'][r,k,~test],inner
            h = prev.regress(*args)[PITCH]
            delta[r,test] = prev.apply(v,{PITCH:h})[PITCH]
            params = current.fit(*args)
            corrections = current.apply(v,{key:params[key] for key in keys})
            first[r,test],second[r,test] = [corrections[key] for key in keys]
            cue_models[r,k] = harm.train(x[~test,:2],inner)
    b = base.mean(0)
    p = bounded(b,(delta+.5*mic).mean(0),.4,0,4.)
    result = {'adjusted':b,GUARD:bounded(b,delta.mean(0),.4,0),BOTH:p}
    for key,v in zip(estimates(),[first,second]):
        result[key] = current.gate(b,v.mean(0),key.split('_')[1])
    e = np.full((*base.shape,4),np.nan)
    for (r,k),fit in cue_models.items():
        mask = d['blocks'][r]==k
        e[r,mask] = harm.residual(z[mask],p[mask],fit)
    result.update(harm.variants(p,e.mean(0)))
    for key,prior in dev().items():
        np.testing.assert_allclose(result[key][:,:2],prior[:,:2],atol=1.e-5)
    assert np.isfinite(list(result.values())).all()
    return result


def compare_cues(cues):
    a = pd.read_csv(ROOT/'partners.csv')
    a = a[a['mode']=='native']
    i,j = [np.searchsorted(KEEP,a[k]) for k in ['light','medium']]
    records = []
    for c,key in enumerate(CUES):
        gap = (cues[i,:,c]-cues[j,:,c])*(-1 if key=='tilt' else 1)
        np.testing.assert_allclose(gap[:,0],a[key],atol=1.e-5)
        for k,mode in enumerate(NAMES):
            g = pd.Series(.5+.5*np.sign(gap[:,k]),index=i)
            records.append(dict(path=mode,cue=key,available=g.count(),speakers=g.groupby(level=0).mean().count(),
                fraction=g.groupby(level=0).mean().mean(),chosen=(gap[a.chosen,k]>0).sum(),
                chosenN=np.isfinite(gap[a.chosen,k]).sum()))
    pd.DataFrame(records).to_csv(ROOT/'channel-cues.csv',index=False)


def offsets(result,d):
    # Diagnostic controls on the eight additional paths. Match the panel-wide amount of
    # downward movement with a score-only rule independently on each path. Never deployed.
    from external049 import draws
    y = d['y']
    b = result[BOTH][:,2:]
    w = np.exp(-.5*((b-3.65)/.50)**2)
    rows = []
    for key in HARM:
        v = result[key][:,2:]
        q = b-w*((b-v).mean(0)/w.mean(0))
        np.testing.assert_allclose(q.mean(0),v.mean(0))
        for name,subset in [('all',np.ones(len(y),bool)),('light',y<3.4),('medium',(y>=3.4)&(y<4.6)),
                            ('heavy',y>=4.6),('long',d['seconds']>=10)]:
            def error(scores):
                return abs(scores[subset]-y[subset,None]).mean(1)
            base,null,probe = [error(x) for x in (b,q,v)]
            for ref,x in [('prior',base),('offset',null)]:
                delta = probe-x
                lo,hi = np.quantile(draws(len(x))@delta/len(x),[.025,.975])
                rows.append(dict(name=key,comparison=ref,subset=name,n=len(x),reference=x.mean(),
                                 candidate=probe.mean(),delta=delta.mean(),lo=lo,hi=hi))
    pd.DataFrame(rows).to_csv(ROOT/'channel-intervals.csv',index=False)


def summarize(result,d):
    ratings = d['y']
    light = ratings<3.4
    heavy = ratings>=4.6
    long = d['seconds']>=10
    rows = []
    by = []
    for key,z in result.items():
        err = abs(z-ratings[:,None])
        gap = abs(z-z[:,:1])
        for j,path in enumerate(NAMES):
            rows.append(dict(name=key,path=path,mae=err[:,j].mean(),light=err[light,j].mean(),
                 heavy=err[heavy,j].mean(),long=err[long,j].mean(),missed=(z[light,j]>=3.4).sum(),
                 falseLight=(z[~light,j]<3.4).sum(),mic=gap[:,j].mean(),large=(err[:,j]>1).sum()))
        # Primary comparison beyond the original two readings. Each speaker has equal weight.
        s = z[:,2:]<3.4
        e = err[:,2:]
        reference = result[BOTH][:,2:]<3.4
        by.append(dict(name=key,mae=e.mean(),light=e[light].mean(),heavy=e[heavy].mean(),
            long=e[long].mean(),mic=gap[:,2:].mean(),p90=np.quantile(gap[:,2:],.9),
            missed=(~s[light]).sum(),falseLight=s[~light].sum(),large=(e>1).sum(),
            crossing=(s!=s[:,:1]).any(1).sum(),recovered=(s[light]&~reference[light]).any(1).sum(),
            extraFalse=(s[~light]&~reference[~light]).any(1).sum()))
    pd.DataFrame(rows).to_csv(ROOT/'channels.csv',index=False)
    m = pd.DataFrame(by)
    m.to_csv(ROOT/'channel-summary.csv',index=False)
    print(m[m.name.isin(['adjusted',BOTH,*estimates(),*HARM])].round(4).to_string(index=False))


if __name__=='__main__':
    verify()
    pulse,cues = archive()
    compare_cues(cues)
    d = read('dev')
    pred = scores(pulse,d)
    np.savez(ROOT/'channel-scores.npz',**pred)
    offsets(pred,d)
    summarize(pred,d)
