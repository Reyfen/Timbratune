"""Apply smaller doses of pitch correction to unmodified scores. No tuning on listener data."""
import numpy as np
import pandas as pd
from disagree049 import ROOT,sample,paths
from hybrid049 import read
from panel47 import objective


def variants(p,q,v):
    # q and v contain the matched resynthesis control, halfway and full pitch shift.
    yield 'original',p
    for j,key in enumerate(['roundtrip','half','centered']):
        yield key,q[...,j]
    effect = q[...,2]-q[...,0]
    for g in [.125,.25,.5,.75,1.]:
        yield f'fraction-{g:g}',(p+g*effect).clip(1,7)
        yield f'bounded-{g:g}',(p+g*effect.clip(-.4,.4)).clip(1,7)
        old = np.interp(v[...,2],[0,10,12.5,20],[1,3.4,4.6,7])
        # Permit a small move only when the centered release supports the same direction.
        valid = (v[...,2]>=0)&(v[...,2]<20)
        delta = np.sign(effect)*np.minimum(abs(effect),np.maximum(0,(old-p)*np.sign(effect)))
        yield f'agree-{g:g}',(p+g*np.where(valid,delta.clip(-.4,.4),0)).clip(1,7)


def external():
    t,f,ids = sample()
    t = pd.read_csv(ROOT/'pairs.csv')
    v = read('pitch-inputs')
    np.testing.assert_array_equal(ids,v['id'])
    x,y = paths(f,'023')
    p = np.stack([z.loc[ids,'adjusted'] for z in [x,y]],axis=1)
    q = v['scores'].swapaxes(0,1)
    rows = []
    i,j = ids.get_indexer(t.left),ids.get_indexer(t.right)
    assert min(i.min(),j.min())>=0
    for name,w in variants(p,q[...,0],q[...,1]):
        d = w[i]-w[j]
        both = (d>0).all(1)
        op = t.pitch_group=='opposed'
        rows.append(dict(method=name,mic1=(d[:,0]>0).sum(),mic2=(d[:,1]>0).sum(),
                         both=both.sum(),flips=(d[:,0]*d[:,1]<0).sum(),opposed=both[op].sum(),
                         op28=both[t.legacy_only&op].sum(),win94=both[t.legacy_only].sum(),
                         gap=abs(w[:,0]-w[:,1]).mean(),contrast=abs(d).mean()))
    return pd.DataFrame(rows).set_index('method')


def rated():
    d = read('dev')
    v = read('center')
    p = read('rounds')['adjusted'][:,:,:2]
    h = read('heldout-pairs')
    i,j = h['i'],h['j']
    use = d['blocks'][:,i]==d['blocks'][:,j]
    y = d['y']
    rows = []
    for name,s in variants(p,v['p'],v['old'][None]):
        diff = ((s[:,i]-s[:,j])*use[:,:,None]).sum(0)
        both = (diff>0).all(1)
        mask = h['eligible']&(h['gap']>2)
        assert mask.sum()==178
        w = s.mean(0)
        e = abs(w-y[:,None])
        rows.append(dict(method=name,direct=both[h['eligible']].sum(),directOpposed=both[mask].sum(),
                         directFlips=(diff[mask,0]*diff[mask,1]<0).sum(),
                         mae=e.mean(),light=e[y<3.4].mean(),heavy=e[y>=4.6].mean(),
                         long=e[d['seconds']>=10].mean(),big=(e>1).sum(),
                         cost=objective(w,y[:,None],(3,3,0)).mean(),sim=abs(w[:,0]-w[:,1]).mean()))
    return pd.DataFrame(rows).set_index('method')


if __name__=='__main__':
    result = external().join(rated())
    base = result.loc['original']
    assert (base.both,base.direct,base.directOpposed,base.flips)==(110,2891,100,34)
    result.to_csv(ROOT/'dose.csv')
    print(result.round(4).to_string())
