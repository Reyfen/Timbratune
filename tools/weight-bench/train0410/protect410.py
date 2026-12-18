"""Follow-up to the screen. Limit correction size and preserve light scores on every reading."""
import numpy as np
import pandas as pd
from nuisance410 import ROOT,cache,read,protect,apply,saved
from screen410 import common,metrics

FIRST = 'phase-1-error_light'
GUARD = 'phase-0.25-anchor_0.4_0'  # Additional development choice. See the long-file check.
GUARDED = ['phase-1-error','phase-0.25-anchor','phase-1-anchor','phase-0.25-error']


def smooth(u):
    v = np.clip(u,0,1)
    return v*v*(3-2*v)


def bounded(p,delta,cap,high,floor=3.4):
    # No upward adjustment when the input score is already in the light range.
    # Fade into the full correction instead of jumping at the reporting boundary.
    step = cap*np.tanh(delta/cap)
    step -= np.maximum(step,0)*(1-smooth((p-floor)/.65))
    if high:
        step -= np.minimum(step,0)*smooth((p-4.1)/.8)
    return (p+step).clip(1,7)


def variants(p,v):
    result = {'adjusted':p,FIRST:protect(p,v['phase-1-error'],'light'),
              'unguarded':protect(p,v['phase-1-error'],'free')}
    for k in GUARDED:
        for cap in [.08,.15,.25,.4]:
            for high in [0,1]:
                score = bounded(p,v[k],cap,high)
                if p.ndim==3:
                    # For individual ratings, apply the protection to the actual ensemble.
                    score = bounded(p.mean(0),v[k].mean(0),cap,high)[None]
                result[f'{k}_{cap:g}_{high}'] = score
    return result


def selected():
    return (ROOT/'follow.txt').read_text(encoding='utf-8').strip()


def trials():
    raw = cache(ROOT/'corrections.npz')
    return variants(raw.pop('base'),raw)


def infer(d):
    models = {k:v for k,v in saved().items() if k in GUARDED}
    q = apply(np.c_[d['x'],d['phase']],models)
    all_p = variants(d['base'],q)
    return {k:all_p[k] for k in ['adjusted','unguarded',FIRST,selected(),GUARD]}


def matched(h,data,p,delta,cap,high,floor=3.4):
    # Each endpoint's estimate and protection use only their common unseen models.
    i,j = h['i'],h['j']
    use = data['blocks'][:,i]==data['blocks'][:,j]
    def mean(z,k):
        return (z[:,k,:2]*use[...,None]).sum(0)/use.sum(0).clip(1)[:,None]
    def endpoint(k):
        return bounded(mean(p,k),mean(delta,k),cap,high,floor)
    gap = endpoint(i)-endpoint(j)
    m = h['eligible']
    both = (gap>0).all(1)
    op = m&(h['gap']>2)
    return dict(direct=both[m].sum(),opposed=both[op].sum(),
                opposedLight=both[op&(data['y'][j]<3.4)].sum(),flips=(gap[m,0]*gap[m,1]<0).sum())


def run():
    data = read('dev')
    h = read('heldout-pairs')
    raw = cache(ROOT/'corrections.npz')
    rows = []
    for name,p in trials().items():
        info = metrics(p,data)
        base = data['base'][:,:2]
        step = p.mean(0)[:,:2]-base
        if len(p)==1:
            k,cap,high = name.split('_')
            pairs = matched(h,data,raw['base'],raw[k],float(cap),int(high))
            assert not ((step>1.e-6)&(base<3.4)).any()
        else:
            pairs = common(p,data,h)
        rows.append(dict(name=name,**info,**pairs,increases=int(((step>1.e-6)&(base<3.4)).sum())))
    df = pd.DataFrame(rows).set_index('name')
    base = df.iloc[0]
    keys = ['light','bias','missed','mic','mae','cost','falseLight','heavy','big']
    df['safe'] = ((df[keys]<=base[keys]+1.e-9).all(1)&(df.pitch<base.pitch)&(df.opposed>=base.opposed)&
                  (df.increases==0)&(df.long<=base.long+.005))
    df.to_csv(ROOT/'follow.csv')
    pool = df.iloc[3:]
    valid = pool[pool.safe]
    if valid.empty:
        # Keep a fixed secondary comparison even when no configuration clears all checks.
        name = 'phase-1-error_0.15_1'
    else:
        name = valid.pitch.idxmin()
    (ROOT/'follow.txt').write_text(name,encoding='utf-8')
    print('Follow-up passing',len(valid),'reporting',name)
    print(df.loc[[name]].round(4).to_string())


if __name__=='__main__':
    run()
