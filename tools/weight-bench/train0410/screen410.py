"""Development selection. Inspect external results only after writing the choice."""
import numpy as np
import pandas as pd
from panel47 import objective
from nuisance410 import ROOT,cache,read,protect,GUARDS


def variants():
    corrections = cache(ROOT/'corrections.npz')
    p = corrections.pop('base')
    yield 'adjusted',p
    for key,v in corrections.items():
        for guard in GUARDS:
            yield key+'_'+guard,protect(p,v,guard)


def metrics(scores,d):
    y = d['y']
    p = scores.mean(0)
    err = p[:,:2]-y[:,None]
    light = y<3.4
    heavy = y>=4.6
    wrong = err[light]
    delta = abs(p[:,3:5]-p[:,2:3])
    return dict(pitch=delta.mean(),pitchLight=delta[light].mean(),pitchHeavy=delta[heavy].mean(),
                fixed=abs(p[:,5]-p[:,2]).mean(),tract=abs(p[:,6:]-p[:,2:3]).mean(),
                mic=abs(p[:,0]-p[:,1]).mean(),cost=objective(p[:,:2],y[:,None],(3,3,0)).mean(),
                mae=abs(err).mean(),clean=abs(err[:,0]).mean(),degraded=abs(err[:,1]).mean(),
                light=abs(wrong).mean(),bias=wrong.mean(),inward=np.maximum(0,wrong).mean(),
                missed=(p[light,:2]>=3.4).sum(),falseLight=(p[~light,:2]<3.4).sum(),
                heavy=abs(err[heavy]).mean(),middle=abs(err[~(light|heavy)]).mean(),
                long=abs(err[d['seconds']>=10]).mean(),big=(abs(err)>1).sum(),spread=p[:,:2].std())


def common(scores,d,held):
    i,j = held['i'],held['j']
    use = d['blocks'][:,i]==d['blocks'][:,j]
    gap = ((scores[:,i,:2]-scores[:,j,:2])*use[:,:,None]).sum(0)
    m = held['eligible']
    both = (gap>0).all(1)
    op = m&(held['gap']>2)
    return dict(direct=both[m].sum(),opposed=both[op].sum(),
                opposedLight=both[op&(d['y'][j]<3.4)].sum(),flips=(gap[m,0]*gap[m,1]<0).sum())


def screen():
    d = read('dev')
    h = read('heldout-pairs')
    rows = []
    for name,p in variants():
        rows.append(dict(name=name,**metrics(p,d),**common(p,d,h)))
    t = pd.DataFrame(rows).set_index('name')
    base = t.iloc[0]
    assert (base.direct,base.opposed,base.opposedLight)==(2891,100,54)
    criteria = ['mae','cost','light','bias','mic','missed']
    t['pass_main'] = (t.pitch<base.pitch)&(t[criteria]<=base[criteria]+1.e-9).all(1)
    t['pass_extra'] = t.pass_main & (t.falseLight<=base.falseLight)&(t.big<=base.big)&(t.heavy<=base.heavy)&(t.opposed>=base.opposed)
    t.to_csv(ROOT/'screen.csv')
    print('Main / extra',t.pass_main.sum(),t.pass_extra.sum())
    pool = t[t.pass_extra] if t.pass_extra.any() else t[t.pass_main]
    if len(pool):
        lead = pool.pitch.idxmin()
        (ROOT/'selected.txt').write_text(lead,encoding='utf-8')
        print('Selected',lead)
    print(t.iloc[:1].to_string())


if __name__=='__main__':
    screen()
