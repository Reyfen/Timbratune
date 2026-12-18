"""Uncertainty, disagreement triage and ablation checks. No fitting here."""
import numpy as np
import pandas as pd
from external049 import draws
from compare049 import load,paths,diff,ROOT
from hybrid049 import read
from correct049 import legacy

BLEND = 'distilled-flat-0.2-1.15'
NO_RELEASE = 'speaker-flat-0.2-1.15'
SHOW = ['adjusted','raw-0.1','embedding-0-0.35',BLEND,NO_RELEASE,'pitch-0.2','cancel-source-6-plain-0.5']


def pairs(left,right,values,keys,metric,base,rows):
    ids,inv = np.unique(np.r_[left,right],return_inverse=True)
    l,r = np.split(inv,2)
    draws0 = draws(len(ids))
    total = np.zeros((len(draws0),len(keys)+1))
    for pos in range(0,len(l),256):
        s = slice(pos,pos+256)
        wt = draws0[:,l[s]]*draws0[:,r[s]]
        total[:,:-1] += wt@values[s].astype(float)
        total[:,-1] += wt.sum(1)
    estimate = np.divide(total[:,:-1],total[:,-1:],out=np.zeros_like(total[:,:-1]),where=total[:,-1:]!=0)
    interval(keys,values,estimate[total[:,-1]>0],metric,base,rows)


def interval(keys,data,sim,metric,base,rows):
    for k,name in enumerate(keys):
        j = keys.index(base)
        lo,hi = np.quantile(sim[:,k]-sim[:,j],[.025,.975])
        rows.append(dict(test=metric,n=len(data),model=name,base=base,value=data[:,k].mean(),
                         delta=data[:,k].mean()-data[:,j].mean(),lo=lo,hi=hi))


def audit():
    t,f,ids,_ = load()
    x,y = paths(f,'023')
    keys = ['legacy',*SHOW]
    d,e = [diff(t,z,keys).values for z in [x,y]]
    results = []
    opposed = t.pitch_group=='opposed'
    for k,h in [('vctk-both',(d>0)&(e>0)),('vctk-flips',(d>0)!=(e>0))]:
        for label,m in [('all',t.index>=0),('opposed',opposed)]:
            pairs(t.left[m],t.right[m],h[m],keys,k+'-'+label,'adjusted',results)
    for suffix,data in [('mic1',d),('mic2',e)]:
        t['trial_'+suffix] = data[:,keys.index(BLEND)]
    t['priority'] = t.repeat_win&opposed&(t.legacy_other_both*2>t.texts)
    t['confirmed_other_proxy'] = t.bright_mic1<0
    assert t.priority.sum()==5
    t.to_csv(ROOT/'review.csv',index=False)
    steps = []
    for mic in ['mic1','mic2']:
        other = 'mic2' if mic=='mic1' else 'mic1'
        old = t['legacy_'+mic]
        new = t['adjusted_'+mic]
        conflict = old*new<0
        firm = (t['half1_'+mic]*old>0)&(t['half2_'+mic]*old>0)&(abs(old)>3)
        for key,m in [('disagree',conflict),('consistent',conflict&firm),
                      ('close-new',conflict&firm&(abs(new)<.5))]:
            steps.append(dict(mic=mic,test=key,n=m.sum(),release_ok=(old[m]>0).sum(),
                              retained=(old[m]*t.loc[m,'legacy_'+other]>0).sum()))
    pd.DataFrame(steps).to_csv(ROOT/'triage.csv',index=False)
    gaps = abs(x.loc[ids,SHOW]-y.loc[ids,SHOW]).values
    interval(SHOW,gaps,draws(len(ids))@gaps/len(ids),'gap','adjusted',results)
    held = read('heldout-pairs')
    i,j = held['i'],held['j']
    keys = ['release',*SHOW]
    delta = held['delta'][:,:,[list(held['names']).index(k) for k in keys]]
    for key,h in [('direct-both',(delta>0).all(1)),('direct-flips',delta[:,0]*delta[:,1]<0)]:
        for label,m in [('all',held['eligible']),('opposed',held['eligible']&(held['gap']>2))]:
            pairs(i[m],j[m],h[m],keys,key+'-'+label,'adjusted',results)
    dev = read('dev')
    pred = read('dev-pred')
    err = abs(np.stack([pred[k] for k in SHOW],axis=-1)-dev['y'][:,None,None]).mean(1)
    for key,m in [('error',dev['y']>0),('light',dev['y']<3.4),('long',dev['seconds']>=10)]:
        a = err[m]
        interval(SHOW,a,draws(len(a))@a/len(a),key,'adjusted',results)
    pd.DataFrame(results).to_csv(ROOT/'uncertainty.csv',index=False)
    screen = pd.read_csv(ROOT/'screen.csv',index_col='model')
    direct = pd.read_csv(ROOT/'direct.csv')
    assert set(direct.model)==set(screen.index)|{'release'}
    assert len(screen)==370 and not screen.primary.any()
    np.testing.assert_array_equal((d>0).sum(0)[1:],screen.loc[SHOW,'mic1'])
    np.testing.assert_array_equal((e>0).sum(0)[1:],screen.loc[SHOW,'mic2'])
    np.testing.assert_allclose(err.mean(0),screen.loc[SHOW,'mae'])
    old = legacy('dev',dev)
    stats = []
    for name,p in [('legacy',old[:,10:]),('adjusted',dev['base'][:,2:])]:
        for label,col in [('roundtrip',0),('minus3',1),('plus3',2),('flat160',3)]:
            stats.append(dict(model=name,edit=label,change=abs(p[:,col]-p[:,0]).mean(),
                              signed=(p[:,col]-p[:,0]).mean()))
    pd.DataFrame(stats).to_csv(ROOT/'dev-edits.csv',index=False)
    print('Speaker intervals and all checks complete.')


if __name__=='__main__':
    audit()
