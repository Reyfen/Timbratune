"""Which disagreements could survive any monotone relabeling of the model scale?"""
from itertools import combinations
import numpy as np
import pandas as pd
from matrix46 import load
from cohorts47 import read,S,group
from split47 import splits


def uncertainty(n,x,y,contribution,total):
    # Repeated votes and channels are never additional speakers.
    rng = np.random.default_rng(90747)
    values = []
    for _ in range(40):
        weights = rng.multinomial(n,np.full(n,1/n),100)
        w = weights[:,x]*weights[:,y]
        den = w@total
        values.extend((w@contribution)[den>0]/den[den>0])
    return np.quantile(values,[.025,.975])


def direction(g,j):
    i,k = np.where(g.ref.values[:,None]<g.ref.values)
    gap = g.ref.values[k]-g.ref.values[i]
    agree = g.stable.values[i]&g.stable.values[k]
    nearby = group(g,'all_light')[i]&group(g,'all_nearby')[k]
    diff = g.score.values[k]-g.score.values[i]
    pred = (diff>0)+.5*(diff==0)
    rows = []
    for label,mask in [('all',gap>0),('nearby',nearby),('nearby_stable',nearby&agree),
                       ('light_medium',group(g,'all_light')[i]&group(g,'all_medium')[k]),
                       ('strict_near',((g.ref.values[i]>=2.8)&nearby)),
                       ('within_near',group(g,'all_nearby')[i]&group(g,'all_nearby')[k])]:
        for size in [.25,.5,.75,1.]:
            take = mask&(gap>=size)
            if not np.any(take):
                continue
            x,y = i[take],k[take]
            points = pred[take]
            lo,hi = uncertainty(len(g),x,y,points,np.ones(len(x)))
            rows.append(dict(path=j,group=label,minimum=size,pairs=len(x),one=len(np.unique(x)),two=len(np.unique(y)),
                reversed=(points==0).sum(),right=(points==1).sum(),rate=points.mean(),lo=lo,hi=hi,
                margin=np.median(diff[take]),strong=(diff[take]<=-.5).sum()))
    p = pd.DataFrame(dict(one=g.code.values[i],two=g.code.values[k],vote_gap=gap,model_gap=diff,stable=agree,
         first_hz=g.pitch.values[i],second_hz=g.pitch.values[k],first_h12=g.corrected12.values[i],
         second_h12=g.corrected12.values[k],size_delta=g['size'].values[k]-g['size'].values[i]))
    p[nearby].sort_values('model_gap').to_csv(S/f'order-pairs-{j}.csv',index=False)
    return rows


def independent(a,v):
    # Screen on one half of votes. Compare held-out votes and the model against
    # the exact same screening order. Ties count as half, no groups frozen by the model.
    x,y = splits(v,2)
    i,k = np.array(list(combinations(range(len(a)),2))).T
    screen = x[i,:,None]-x[k,None,:]
    test = y[i,:,None]-y[k,None,:]
    output = (a.score.values[i]-a.score.values[k])[:,None,None]
    signs = lambda z:.5+.5*np.sign(z*screen)
    truth,est = signs(test),signs(output)
    rows = []
    for name,keep in [('full',np.ones_like(screen,bool)),('both_below_4',(x[i,:,None]<4)&(x[k,None,:]<4)),
                      ('both_above_4',(x[i,:,None]>4)&(x[k,None,:]>4)),
                      ('upper_pitch',((a.pitch.values[i]>=a.pitch.median())&(a.pitch.values[k]>=a.pitch.median()))[:,None,None])]:
        for gap in [.5,1.]:
            allowed = keep&(abs(screen)>=gap)
            total = allowed.sum((1,2))
            use = total>0
            mean = lambda z:z[allowed].mean()
            contribution = ((est-truth)*allowed).sum((1,2))
            lo,hi = uncertainty(len(a),i[use],k[use],contribution[use],total[use])
            rows.append(dict(scope=name,minimum=gap,pairs=use.sum(),choices=total.sum(),unused=mean(truth),
                     model=mean(est),excess=mean(est-truth),lo=lo,hi=hi))
    return rows


if __name__=='__main__':
    d = read('readers')
    v,_ = load()
    tables = [direction(g.reset_index(drop=True),j) for j,g in d.groupby('path')]
    out = pd.DataFrame(tables[0]+tables[1])
    out.to_csv(S/'ordering.csv',index=False)
    print(out.query("group=='nearby' or group=='nearby_stable'").round(3).to_string(index=False))
    pd.DataFrame(independent(d[d.path==0],v)).to_csv(S/'order-split.csv',index=False)
