"""Paired uncertainty, ceiling checks and transfer between independent performances."""
import numpy as np
import pandas as pd
from panel47 import KEEP, objective
from inner48 import DIR
from gates48 import GRADE, MAIN

SELECT = ['split','focus','even','all','duration','constant',MAIN,'linear-quality',
          'hard-neural-quality','stable-quality','stable-linear-quality','time-linear',
          'time-neural','time-stable','residual-quality']
FIXED = [MAIN,'linear-quality','hard-neural-quality','stable-quality','stable-linear-quality']


def read(key):
    with np.load(DIR/(key+'.npz')) as file:
        return dict(file)


def loss(p,y):
    return objective(p,y,GRADE)


def intervals(z,a):
    rng = np.random.default_rng(4807)
    y = a['y']
    keys = ['previous',*SELECT]
    p = z['outer'].mean(1,dtype=float)
    u = np.stack([a['old'][:,:2],*[p[list(z['methods']).index(k),:,:2] for k in SELECT]])
    rows = []
    for group,mask in [('all',np.ones(len(y),bool)),('light',y<3.4),('medium',abs(y-4)<.6),
                       ('heavy',y>=4.6),('long',a['long'])]:
        n = mask.sum()
        w = rng.multinomial(n,np.ones(n)/n,size=20000)/n
        for metric,score in [('cost',loss(u,y[:,None]).mean(-1)),('mae',abs(u-y[:,None]).mean(-1)),
                             ('gap',abs(u[:,:,1]-u[:,:,0]))]:
            avg = score[:,mask]
            stats = avg@w.T
            for base in ['all','previous','duration','split',MAIN]:
                b = keys.index(base)
                for i,key in enumerate(keys):
                    d = avg[i]-avg[b]
                    low,high = np.quantile(stats[i]-stats[b],[.025,.975])
                    rows.append((key,base,metric,group,n,d.mean(),low,high,(d<0).sum(),(d>0).sum()))
    pd.DataFrame(rows,columns=['id','base','metric','group','n','delta','low','high','better','worse']).to_csv(
        DIR/'intervals.csv',index=False)


def ceiling(z,a):
    # This diagnostic deliberately uses answers. It is never a selector.
    y = a['y'][:,None]
    p = a['outer'][:,:,:2].mean(0,dtype=float)
    costs = loss(p,y[:,:,None])
    c = costs.mean(1)
    gap = abs(p-y[:,:,None])
    best = c.min(1)
    avg = p.mean(-1)
    diff = np.ptp(p,axis=2)
    same = (p.min(-1)>y+.125)|(p.max(-1)<y-.125)
    misses = ((p.min(-1)>y+1)|(p.max(-1)<y-1))
    tied = np.isclose(c,best[:,None]).sum(1)>1
    largest = abs(avg-y)>1
    other = np.take_along_axis(costs,costs[:,::-1].argmin(-1)[...,None],axis=-1).mean()
    d = dict(best_single=c.mean(0).min(),equal=loss(avg,y).mean(),best_per_speaker=best.mean(),
             best_per_take=costs.min(-1).mean(),perfect_blend=loss(np.clip(y,p.min(-1),p.max(-1)),y).mean(),
             opposite_channel=other,mean_spread=diff.mean(),median_spread=np.median(diff),
             p90_spread=np.quantile(diff,.9),over_quarter=(diff>.25).sum(),
             all_off_same_side=same.sum(),large=largest.sum(),unavoidable=misses.sum(),
             people_missed=misses.any(1).sum(),ties=tied.sum(),
             clear_winner=((np.sort(c,axis=1)[:,1]-best)>.05).sum())
    for i,k in enumerate(['split','focus','even']):
        d[k+'_wins'] = ((~tied)&(c.argmin(1)==i)).sum()
    pd.Series(d).rename('value').to_csv(DIR/'ceiling.csv')
    print(pd.Series(d).round(5).to_string())
    records = []
    for j,key in enumerate(z['methods']):
        v = z['outer'][j,:,:,:2].mean(0,dtype=float)
        weights = z['weights'][j,:,:,:2].mean(0,dtype=float)
        picked = weights.mean(1).argmax(-1)
        clear = np.sort(c,axis=1)[:,1]-best>.05
        # Apply the same blend to both channels, using only the other channel as the example.
        other_pred = (a['outer'][:,:,:2]*z['weights'][j,:,:,1::-1]).sum(-1).mean(0,dtype=float)
        records.append(dict(id=key,best_matches=(picked[~tied]==c[~tied].argmin(1)).sum(),
                            best_clear=(picked[clear]==c[clear].argmin(1)).sum(),
                            transfer_cost=loss(other_pred,y).mean(),transfer_mae=abs(other_pred-y).mean(),
                            severe_speakers=(abs(v-y)>1).any(1).sum(),
                            both_bad=(abs(v-y)>1).all(1).sum(),
                            changed=(weights[:,0].argmax(1)!=weights[:,1].argmax(1)).sum(),
                            strong=(weights.max(2)>.65).sum()))
    pd.DataFrame(records).to_csv(DIR/'choices.csv',index=False)
    rows = []
    for i,j in zip(*np.where(misses)):
        rows.append((f'R{KEEP[i]+1:03d}',j,y[i,0],*p[i,j],avg[i,j],a['old'][i,j]))
    pd.DataFrame(rows,columns=['code','channel','y','split','focus','even','all','previous']).to_csv(
        DIR/'shared-misses.csv',index=False)


def teacher(s):
    v = np.diff(s,axis=2)
    change = v[:,:,[2,5]]
    return dict(correct=(change[...,0]>0).sum(),correct_mic=(change[...,1]>0).sum(),
                move=np.median(change),pitch=np.median(abs(v[:,:,[1,3]])),
                size=np.median(abs(v[:,:,[0,4]])),gap=abs(s[...,1]-s[...,0]).mean())


def actual(s):
    order = s[4:6,None,:]-s[None,:4,:]
    return dict(range=np.ptp(s,1).mean(),same=(order>0).sum(),contrast=order.mean(),
                preferred=(s[4:6,None,:]>s[None,:2,:]).sum(),high_large=(s[4]>s[3]).sum())


def controls(s):
    return dict(words=abs(s[:,0]-s[:,1]).mean(),mic=abs(s[:,0]-s[:,2]).mean(),
                close=abs(s[:,0]-s[:,3]).mean(),pops=abs(s[:,0]-s[:,4]).mean(),
                pitch=abs(s[:,5:6]-s[:,6:8]).mean(),tone=abs(s[:,:1]-s[:,8:10]).mean())


def chunks(s):
    return dict(range=np.ptp(s[:,1:,:],axis=2).mean(),gap=abs(s[:,1]-s[:,2]).mean(),
                same=(s[4:6,None,1:,:]>s[None,:4,1:,:]).sum(),
                preferred=(s[4:6,None,1:,:]>s[None,:2,1:,:]).sum())


def transfer(private):
    # Keep one gate across attempts without letting a query influence its own reference weights.
    for name,shape,score in [('external',(3,2,7,2),teacher),('ears',(37,10),controls),
                             ('local',(8,4),actual),('windows',(8,3,4),chunks)]:
        if name in ['local','windows'] and not private:
            continue
        raw = read(name)
        n = int(np.prod(shape))
        p = raw['context'][-n:,:3].reshape(*shape,3)
        records = []
        for j,key in enumerate(raw['methods']):
            values = raw['scores'][j,-n:].reshape(*shape)
            w = raw['weights'][j,-n:].reshape(*shape,3)
            records.append(dict(id=key,mode='fresh',**score(values)))
            if key not in FIXED:
                continue
            if name=='external':
                references = {'other-phrase':w[:,::-1].mean(axis=2,keepdims=True),
                              'other-phrase-start':w[:,::-1,:1]}
            if name=='ears':
                # Original plus controlled copies use the other reading. Reverse for the words check.
                other = w[:,1:2].repeat(10,axis=1)
                other[:,1] = w[:,0]
                references = {'other-reading':other}
            if name=='local':
                # Same speaker recorded on four devices in six attempts. Leave each attempt out.
                other = w.copy()
                other[:6] = (w[:6].sum(0)-w[:6])/5
                references = {'other-attempts':other}
            if name=='windows':
                # Early section supplies the gate. Only middle and late sections are scored.
                references = {'first-section':w[:,:1]}
            for method,prior in references.items():
                q = (prior*p).sum(-1)
                records.append(dict(id=key,mode=method,**score(q)))
        pd.DataFrame(records).to_csv(DIR/(name+'-checks.csv'),index=False)




def segments(private):
    data = read('bookends')
    full = read('ears')
    assert list(data['methods'])==list(full['methods'])
    records = []
    for key,v,q in zip(data['methods'],data['scores'],full['scores']):
        left = v.reshape(37,3,2)
        for label,a in [('full',q.reshape(37,10)[:,:3]),('bookends',left.mean(2))]:
            records.append(dict(id=key,mode=label,words=abs(a[:,0]-a[:,1]).mean(),
                                mic=abs(a[:,0]-a[:,2]).mean()))
    pd.DataFrame(records).to_csv(DIR/'long-checks.csv',index=False)
    if not private:
        return
    matched,original,spaced = (read(key) for key in ['matched','local','windows'])
    assert list(matched['methods'])==list(original['methods'])==list(spaced['methods'])
    values = []
    for j,key in enumerate(matched['methods']):
        v = matched['scores'][j].reshape(8,5,4)
        w = spaced['scores'][j].reshape(8,3,4)
        for mode,x in [('full',original['scores'][j].reshape(8,4)),('joined',v[:,0]),
                       ('spaced',w.mean(1)),('continuous',v[:,1]),('thirds',v[:,2:].mean(1))]:
            values.append(dict(id=key,mode=mode,**actual(x),**{f'gap{i}':d for i,d in enumerate(x[4]-x[3])},
                               **{f'range{i}':d for i,d in enumerate(np.ptp(x,axis=1))}))
    pd.DataFrame(values).to_csv(DIR/'matched-checks.csv',index=False)
    # Force each channel arm in isolation. This is diagnostic only and never informs a fit.
    from replay47 import Replay
    from stack48 import NAMES
    info = read('private')
    engine = Replay(info['a'],info['h'],info['s'])
    records = []
    for arm in [-1,0,1,2,3]:
        if arm>=0:
            engine.cache.clear()
            engine.route[:] = arm
        p = np.stack([engine.predict(k) for k in NAMES]).reshape(3,8,4)
        for key,x in zip(['split','focus','even','all'],[*p,p.mean(0)]):
            records.append(dict(arm=arm,id=key,**actual(x),**{f'gap{i}':d for i,d in enumerate(x[4]-x[3])}))
    pd.DataFrame(records).to_csv(DIR/'arms.csv',index=False)


def spread(a):
    p = a['outer'][:,:,:2].mean(0,dtype=float)
    gap = np.ptp(p,axis=-1)
    err = abs(p.mean(-1)-a['y'][:,None])
    records = []
    for name,m in [('under 0.1',gap<.1),('0.1 to under 0.25',(gap>=.1)&(gap<.25)),('0.25 and up',gap>=.25)]:
        records.append(dict(group=name,n=m.sum(),mae=err[m].mean(),big=(err[m]>1).sum()))
    pd.DataFrame(records).to_csv(DIR/'agreement.csv',index=False)


if __name__=='__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser()
    parser.add_argument('--private',action='store_true')
    args = parser.parse_args()
    stack,results = read('stack'),read('scores')
    intervals(results,stack)
    ceiling(results,stack)
    transfer(args.private)
    segments(args.private)
    spread(stack)
