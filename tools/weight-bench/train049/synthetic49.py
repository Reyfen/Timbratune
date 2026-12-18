"""Known periodic sources. A stress test for source cues, not perceived voice labels."""
from itertools import product
import numpy as np
import pandas as pd
from scipy import signal
from pulse49 import features,FS,phasors,pulse
from frames49 import DIR

TRACTS = [[730,1090,2440,3450,4300],[270,2290,3010,3550,4320],[300,870,2240,3420,4200]]
RATES = [100,140,180,220,260,300]
DURATIONS = [.35,.45,.55,.65,.75,.85]


def synthetic(hz,peaks,fraction,scale):
    # A pulse rises and falls smoothly, with a known nonzero fraction and fixed skew.
    t = np.arange(FS)/FS
    phase = (hz*t)%1
    rise = .65*fraction
    v = np.where(phase<rise,.5-.5*np.cos(np.pi*phase/rise),
                 np.where(phase<fraction,.5+.5*np.cos(np.pi*(phase-rise)/(fraction-rise)),0.))
    x = np.diff(v,prepend=0.)
    for f,bw in zip(peaks,[90,100,150,240,300]):
        r = np.exp(-np.pi*bw/FS)
        x = signal.lfilter([1],[1,-2*r*np.cos(2*np.pi*f*scale/FS),r**2],x)
    return x/abs(x).max()*.7


def run():
    rng = np.random.default_rng(491)
    h = rng.normal(size=(10,10))+1j*rng.normal(size=(10,10))
    rev = -h*np.exp(2j*np.pi*np.arange(1,11)*17/128)
    np.testing.assert_allclose(phasors(h),phasors(rev),atol=1.e-10)
    np.testing.assert_allclose(pulse(h),pulse(rev),atol=1.e-8)
    rows = []
    for hz,i,scale,f in product(RATES,range(3),[.9,1.1],DURATIONS):
        x = synthetic(hz,TRACTS[i],f,scale)
        y = features(x)
        rows.append(dict(hz=hz,vowel=i,scale=scale,fraction=f,naq=y[0],width=y[1],
                         crest=y[5],flow_gap=y[8],phase=y[48]))
    d = pd.DataFrame(rows)
    d.to_csv(DIR/'synthetic.csv',index=False)
    for field in ['naq','width']:
        result = d.pivot(index=['hz','vowel','scale'],columns='fraction',values=field).values
        rate = (np.diff(result,axis=1)>0).sum()
        nuisance = np.median(np.ptp(result,axis=0))
        effect = np.median(result[:,-1]-result[:,0])
        print(field,rate,'of 180 adjacent increases. Nuisance range',nuisance,'effect',effect)


if __name__=='__main__':
    run()
