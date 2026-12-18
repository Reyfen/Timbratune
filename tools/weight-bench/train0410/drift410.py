"""Additional experiment after reviewing the pitch screen. Couple with the frozen mic correction."""
import numpy as np
import pandas as pd
from time49 import OLD,read as cache
from correct049 import fit,basis,legacy,apply
from nuisance410 import read,ROOT,saved,apply as nuisance
from protect410 import bounded,matched
from screen410 import metrics

CANCEL = 'source-6-plain'
PITCH = 'phase-0.25-anchor'
HALF = 'mic-0.5'


CENTER = 'protect-to-center'
BOTH = 'center-and-mic'


def doses():
    # Exploratory follow-up. Stop upward adjustments to the midpoint, including near misses.
    return [('mic-0.25',.25,3.4),(HALF,.5,3.4),('mic-1',1.,3.4),(CENTER,0.,4.),(BOTH,.5,4.)]


def dev_correction():
    d = read('dev')
    h = read('heldout-pairs')
    rounds = read('rounds')
    raw = cache(ROOT/'corrections.npz')
    p = raw['base']
    np.testing.assert_array_equal(p,rounds['adjusted'])
    scores = {}
    rows = []
    for key,g,floor in doses():
        delta = raw[PITCH]+g*rounds[CANCEL][...,1].clip(-.3,.3)
        scores[key] = bounded(p.mean(0),delta.mean(0),.4,0,floor)[None]
        rows.append(dict(name=key,**metrics(scores[key],d),**matched(h,d,p,delta,.4,0,floor)))
    pd.DataFrame(rows).to_csv(ROOT/'drift.csv',index=False)
    return scores


def fit_external():
    d = read('dev')
    stack = cache(OLD/'stack.npz')
    params = fit(basis(d['x'],legacy('dev',d)),d['y'],stack['outer'][:,:,:2].mean((0,3),dtype=float))
    np.savez(ROOT/'drift-model.npz',idx=params[CANCEL][0],mu=params[CANCEL][1],
             sd=params[CANCEL][2],beta=params[CANCEL][3])
    return {CANCEL:params[CANCEL]}


def from_disk():
    m = cache(ROOT/'drift-model.npz')
    return {CANCEL:(m['idx'],m['mu'],m['sd'],m['beta'],False)}


def external(d,params,check=False):
    a = apply(d['x'],params)[CANCEL][...,1].clip(-.3,.3)
    if check:
        np.testing.assert_allclose((d['base']+.5*a).clip(1,7),
                                   read('vctk-pred')['cancel-source-6-plain-0.5'],atol=1.e-6)
    b = nuisance(np.c_[d['x'],d['phase']],{PITCH:saved()[PITCH]})[PITCH]
    return {k:bounded(d['base'],b+g*a,.4,0,floor) for k,g,floor in doses()}
