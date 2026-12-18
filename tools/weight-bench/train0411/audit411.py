"""One-take checks and equal-magnitude downward-shift controls."""
import numpy as np
import pandas as pd
from adaptive411 import ROOT,PREV,examples,stress,cache
from absolute411 import infer,read,check
from cue411 import apply
from protect410 import GUARD
from drift410 import BOTH
from external049 import draws
from disagree049 import sample,paths,diff,DEST
from panel47 import KEEP
from freeze import verify

HARM = ['first-0.36','slope-0.36','four-0.24']


def estimates():
    return (ROOT/'absolute.txt').read_text(encoding='utf-8').splitlines()


def dev():
    t = cache(ROOT/'heldout.npz')
    t.update({k:v for k,v in cache(ROOT/'harmonics.npz').items() if k in HARM})
    return t


def predict(which):
    if which=='rubber':
        from protect410 import infer as prior
        from drift410 import external,from_disk
        x,b = stress(which,'ears')
        d = dict(x=x[:,:530],phase=x[:,530:],base=b)
        v = {**prior(d),**external(d,from_disk())}
    else:
        x,b = examples(which)
        v = cache(PREV/(which+'-scores.npz'))
    h = apply(x,v[BOTH])
    return {**{k:v[k] for k in ['adjusted',GUARD,BOTH]},**infer(x,b),**{k:h[k] for k in HARM}}


def ranks(pred):
    meta = pd.read_csv(ROOT/'partners.csv')
    rows = []
    levels = {k:i for i,k in enumerate(KEEP)}
    for path,name in enumerate(['native','virtual']):
        a = meta[meta['mode']==name]
        for kind,g in [('chosen',a[a.chosen]),('all',a),('pitch',a[a.pitchGap<=2])]:
            for key,score in pred.items():
                margin = score[g.medium.map(levels),path]-score[g.light.map(levels),path]
                order = .5+.5*np.sign(margin)
                rows.append(dict(name=key,path=name,group=kind,n=len(g),right=(margin>0).sum(),
                                 byLight=pd.Series(order,index=g.light).groupby(level=0).mean().mean(),
                                 margin=margin.mean()))
    pd.DataFrame(rows).to_csv(ROOT/'ordering.csv',index=False)


def controls(pred):
    d = read('dev')
    b = pred[BOTH]
    # Give a score-only offset the same total movement within this panel.
    # This is a retrospective diagnostic, never used for inference.
    w = np.exp(-.5*((b-3.65)/.50)**2)
    extra = {}
    for key in HARM:
        change = (b-pred[key])[:,:2]
        ratio = change.mean()/w[:,:2].mean()
        extra[key+'-offset'] = (b-ratio*w).clip(1,7)
    rows = []
    for key,p in {**pred,**extra}.items():
        m = check(p,pred['adjusted'],d)
        gained = (p[:,:2]<3.4)&(b[:,:2]>=3.4)&(d['y'][:,None]<3.4)
        rows.append(dict(name=key,**m,nRecovered=gained.any(1).sum(),
                         meanMove=abs(p[:,:2]-b[:,:2]).mean()))
    pd.DataFrame(rows).to_csv(ROOT/'panel.csv',index=False)
    ranks({**pred,**extra})


def evaluate():
    verify()
    pp = dev()
    controls(pp)
    d = read('dev')
    t,f,ids = sample()
    np.testing.assert_array_equal(f.id,read('vctk')['id'])
    historical = pd.read_csv(DEST/'disagreements/pairs.csv')
    assert historical.pair.equals(t.pair)
    ext = {k:predict(k) for k in ['ears','psola','vctk','tt','rubber']}
    rows,ci = [],[]
    for key,p in pp.items():
        e = ext['ears'][key].reshape(37,10)
        time = ext['psola'][key].reshape(37,3)
        new = ext['rubber'][key].reshape(37,3)
        z = ext['tt'][key].reshape(8,4)
        f['q'] = ext['vctk'][key]
        x1,x2 = paths(f,'023')
        a,b = [diff(t,x,['q','st']) for x in (x1,x2)]
        both = (a.q>0)&(b.q>0)
        op = a.st>2
        flip = ((a.q>0)!=(b.q>0))
        v = dict(name=key,both=both.sum(),opposed=both[op].sum(),
                 previous=both[historical.legacy_only].sum(),hard=both[op&historical.legacy_only].sum(),
                 flips=flip.sum(),substantial=(flip&(abs(a.q)>.1)&(abs(b.q)>.1)).sum(),
                 tt=((z[4:6,None]-z[None,:4])>0).sum(),device=np.ptp(z,axis=1).mean())
        y = d['y']
        err = abs(p[:,:2]-y[:,None]).mean(1)
        obs = dict(mae=err,light=err[y<3.4],long=err[d['seconds']>=10],heavy=err[y>=4.6],
                   pitch=abs(p[:,3:5]-p[:,2:3]).mean(1),simMic=abs(p[:,0]-p[:,1]),
                   words=abs(e[:,1]-e[:,0]),close=abs(e[:,3]-e[:,0]),pops=abs(e[:,4]-e[:,0]),
                   world=abs(e[:,6:8]-e[:,5:6]).mean(1),praat=abs(time[:,1:]-time[:,:1]).mean(1),
                   rubber=abs(new[:,1:]-new[:,:1]).mean(1),
                   real=abs(x1.loc[ids,'q']-x2.loc[ids,'q']).values)
        if key=='adjusted':
            ref = obs
        for metric,values in obs.items():
            assert np.isfinite(values).all()
            v[metric] = values.mean()
            delta = values-ref[metric]
            lo,hi = np.quantile(draws(len(values))@delta/len(values),[.025,.975])
            ci.append(dict(name=key,metric=metric,n=len(values),change=delta.mean(),lo=lo,hi=hi))
        rows.append(v)
    df = pd.DataFrame(rows)
    df.to_csv(ROOT/'external.csv',index=False)
    pd.DataFrame(ci).to_csv(ROOT/'intervals.csv',index=False)
    print(df[['name','hard','both','flips','tt','world','praat','rubber','real']].round(3).to_string(index=False))


if __name__=='__main__':
    evaluate()
