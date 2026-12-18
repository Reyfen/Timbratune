"""Does differencing on a fixed device let the release contribute to tracking attempts?"""
import numpy as np
import pandas as pd
from hybrid049 import read,ROOT
from correct049 import legacy
from disagree049 import sample,paths,SENTENCES


def states(name,shape):
    d = read(name)
    return np.stack([d['base'],legacy(name,d),12*d['x'][:,0]],axis=-1).reshape(*shape,3)


def step(d,g,mode):
    p,old,pitch = np.moveaxis(d,-1,0)
    if mode=='baseline':
        return p
    if mode=='pitch':
        return p+g*np.tanh(pitch/6)
    return p+g*np.tanh((old+(.35*pitch if mode=='residual' else 0))/4)


def run():
    tt = states('tt',(8,4))
    delta = tt[4:6,None]-tt[None,:4]
    te = np.diff(states('teacher',(3,2,7,2)),axis=2)
    ears = states('ears',(37,10))
    _,f,ids = sample()
    def pair(s):
        return np.stack([z[['adjusted','legacy','st']].reindex(ids).to_numpy() for z in paths(f,s)],axis=1)
    variations = np.concatenate([pair(s)-pair('023') for s in SENTENCES],axis=0)
    variations = variations[np.isfinite(variations).all((1,2))]
    rows = []
    for mode,g in [('baseline',0)]+[(s,v) for s in ['raw','residual','pitch'] for v in [.05,.1,.2,.35]]:
        calc = lambda d:step(d,g,mode)
        a = calc(delta)
        b = calc(te)
        c = b[:,:,[2,5]]
        w = calc(variations)
        rows.append(dict(mode=mode,gain=g,correct=(a>0).sum(),four=(a>0).all(2).sum(),
                         mean=a.mean(),range=np.ptp(a,axis=2).mean(),highLarge=(a[0,3]>0).sum(),
                         teacher=(c[...,0]>0).sum(),teacherMic=(c[...,1]>0).sum(),
                         teacherGap=abs(c[...,0]-c[...,1]).mean(),teacherPitch=np.median(abs(b[:,:,[1,3]])),
                         teacherSize=np.median(abs(b[:,:,[0,4]])),words=abs(calc(ears[:,1]-ears[:,0])).mean(),
                         pitch=abs(calc(ears[:,6:8]-ears[:,5:6])).mean(),
                         repeated=len(w),textChange=abs(w).mean(),textGap=abs(w[:,0]-w[:,1]).mean()))
    out = pd.DataFrame(rows)
    out.to_csv(ROOT/'progress.csv',index=False)
    print(out.round(3).to_string(index=False))


if __name__=='__main__':
    run()
