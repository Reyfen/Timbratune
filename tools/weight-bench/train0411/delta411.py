"""Second approach. Predict a signed correction from differences and pitch interactions."""
from functools import lru_cache
import numpy as np
from scipy.linalg import solve
from adaptive411 import (ROOT,CUES,VIEWS,panel,examples,stress,train,append,train_rows,
                         changes,shifted,deliberate,evaluate)
from choose411 import summarize
import pandas as pd

VARS = dict(cues=CUES,timing=VIEWS['timing'],spectrum=VIEWS['spectrum'],
            mixed=np.r_[CUES,560:616,1:22],spectralTiming=np.r_[22:182,530:616])
REGS = [.01,.1,1.]


def design(r,mu,sd,idx):
    # Every column changes sign with the recording order.
    z = ((r[:,:,idx]-mu[idx])/sd[idx]).clip(-4,4)
    d = changes(z)
    p = changes(r)[:,0]*12
    u = np.tanh(p/4)
    basis = np.c_[d,u[:,None]*abs(d),u[:,None]*z.mean(1)]
    return np.c_[p.clip(-8,8)/4,u,basis/np.sqrt(len(idx))]


@lru_cache(None)
def fit(held):
    t,mu,sd,_,_ = train(held)
    keep = np.arange(3)!=held
    v,p = examples('teacher')
    teach = append(v.reshape(3,2,7,2,-1)[keep],p.reshape(3,2,7,2)[keep],t)
    ev,ep = stress('praat','VVD')
    edit = append(ev.reshape(3,24,-1)[keep],ep.reshape(3,24)[keep],t)
    dev = append(*panel(),t)
    fits = {}
    for kind in ['target','retain']:
        r,y,w = train_rows(dev,teach,edit,kind)
        target = y-changes(r)[:,-1]
        for k,idx in VARS.items():
            f = design(r,mu,sd,idx)
            gram = (f.T*w)@f
            rhs = (f.T*w)@target
            for reg in REGS:
                beta = solve(gram+reg*np.eye(len(gram)),rhs,assume_a='pos')
                fits[f'{k}-{kind}-{reg:g}'] = (k,beta)
    return mu,sd,fits


def correct(r,held,only=None):
    mu,sd,fits = fit(held)
    d = changes(r)
    fade = 1/(1+(d[:,0]*12/7)**4)
    res,features = {},{}
    for name,(k,beta) in fits.items():
        key = 'delta-'+name
        if only is not None and key not in only and key+'-fade' not in only:
            continue
        if k not in features:
            features[k] = design(r,mu,sd,VARS[k])
        out = (features[k]@beta).clip(-.45,.45)
        res[key] = d[:,-1]+out
        res[key+'-fade'] = d[:,-1]+out*fade
    return res


def picks():
    return (ROOT/'winners.txt').read_text(encoding='utf-8').splitlines()+[
        (ROOT/'delta.txt').read_text(encoding='utf-8').strip()]


def forecast(r,held=-1):
    names = picks()
    result = {**evaluate(r,train(held),names),**correct(r,held,names)}
    return {k:result[k] for k in ['adjusted','tracker','full','bounded',*names]}


def choose():
    rows = []
    for j in range(3):
        def select(a,s):
            return append(a.reshape(3,-1,616)[j],s.reshape(3,-1)[j],train(j)[0])
        groups = {**deliberate(select(*examples('teacher'))),**shifted(select(*stress('praat','VVD')))}
        estimates = {}
        for k,x in groups.items():
            v = correct(x,j)
            rev = correct(x[:,::-1],j)
            np.testing.assert_allclose(np.array(list(v.values())),-np.array(list(rev.values())),atol=1.e-9)
            estimates[k] = v
        rows.append(estimates)
    stats = pd.DataFrame([dict(name=name,**summarize({k:np.concatenate([r[k][name] for r in rows])
                                    for k in rows[0]})) for name in rows[0]['control']]).set_index('name')
    ref = pd.read_csv(ROOT/'teacher.csv',index_col='name').loc['tracker']
    stats['retain'] = ((stats.native>=ref.native)&(stats.sim>=ref.sim)&(stats.both>=ref.both)&
                       (stats.clear>=ref.clear)&(stats.contrast>=.8*ref.contrast))
    for k in ['pitch','size','mic','shift']:
        stats[k+'Equal'] = stats[k]*ref.contrast/stats.contrast.clip(.05)
    stats['utility'] = (stats.native+stats.sim+2*stats.both+stats.clear+stats.control
                        +stats.against+stats['with']-12*(stats.pitchEqual+stats.sizeEqual+
                        stats.micEqual+stats.shiftEqual))
    stats.to_csv(ROOT/'delta.csv')
    valid = stats[stats.retain]
    name = (valid if len(valid) else stats).utility.idxmax()
    (ROOT/'delta.txt').write_text(name,encoding='utf-8')
    print('Eligible',len(valid),'of',len(stats),'reporting',name)
    print(stats.loc[[name]].round(3).to_string())


if __name__=='__main__':
    choose()
