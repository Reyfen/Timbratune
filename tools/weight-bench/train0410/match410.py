"""Independent same-person checks. Keep directions, size of changes and negative controls separate."""
import numpy as np
import pandas as pd
from relative410 import ROOT,cache,relative,data,teach_metrics
from protect410 import FIRST,GUARD,infer
from change410 import more


def paired(name):
    d = data(name)
    if name=='teacher':
        preds = cache(ROOT/'relative-teacher.npz')
        pred = {k:v.ravel() for k,v in preds.items()}
    else:
        pred = relative(d)
    choice = (ROOT/'relative.txt').read_text(encoding='utf-8')
    learner = choice.split('_')[0]+'_1'
    controls = infer(d)
    return {'adjusted':pred['adjusted'], 'pitch':controls[FIRST], 'guard':controls[GUARD],
            'learned':pred[learner], 'relative':pred[choice],
            'together':pred[choice]+.5*(controls[GUARD]-pred['adjusted']),
            **more(d,pred[choice],controls['unguarded'],'loo' if name=='teacher' else -1)}


def order(p,actual,step):
    i,j = np.triu_indices(4,1)
    delta = actual[:,j]-actual[:,i]
    use = abs(delta)>=step
    d = (p[:,j]-p[:,i])*np.sign(delta)[...,None]
    x = d[use]
    return dict(n=len(x),speakers=use.any(1).sum(),native=(x[:,0]>0).sum(),sim=(x[:,1]>0).sum(),
                both=(x>0).all(1).sum(),flips=(x[:,0]*x[:,1]<0).sum(),gap=abs(x[:,1]-x[:,0]).mean())


def long_checks():
    d = data('long')
    assert len(d['people'])==50
    c = d['c35'].reshape(50,4)
    h = d['c50'].reshape(50,4)
    hz = d['x'][::2,0].reshape(50,4)*12
    i,j = np.triu_indices(4,1)
    change = c[:,j]-c[:,i]
    rise = hz[:,j]-hz[:,i]
    large = abs(change)>=.08
    rows = []
    for key,v in paired('long').items():
        z = v.reshape(50,4,2)
        diff = z[:,j]-z[:,i]
        trials = {'effort':(np.tile(np.arange(4),(50,1)),1),'contact35':(c,.08),'contact50':(h,.08)}
        for name,(actual,step) in trials.items():
            rows.append(dict(model=key,comparison=name,**order(z,actual,step)))
        for name,keep in [('opposed',large&(rise*np.sign(change)>2)),('near',large&(abs(rise)<=2))]:
            x = (diff*np.sign(change)[...,None])[keep]
            rows.append(dict(model=key,comparison=name,n=len(x),speakers=keep.any(1).sum(),
                             native=(x[:,0]>0).sum(),sim=(x[:,1]>0).sum(),both=(x>0).all(1).sum(),
                             flips=(x[:,0]*x[:,1]<0).sum(),gap=abs(x[:,1]-x[:,0]).mean() if len(x) else np.nan))
    pd.DataFrame(rows).to_csv(ROOT/'paragraphs.csv',index=False)


def run():
    sets = {key:paired(key) for key in ['teacher','tt','dsfd','ears','psola']}
    meta = pd.read_csv(ROOT/'dsfd.csv')
    rows,details = [],[]
    for key in sets['tt']:
        def select(name):
            return sets[name][key]
        z = select('tt').reshape(8,4)
        w = z[4:6,None]-z[None,:4]
        r = teach_metrics(select('teacher').reshape(3,2,7,2))
        t = meta.assign(q=select('dsfd')).pivot(index=['path','text'],columns='setting',values='q')
        d = t['low-low-high']-t['low-low-low']
        # The other light configurations also change resonance, so keep this as a joint control.
        same = t[['low-low-low','med-med-low','high-high-low']].dropna()
        dsd = abs(same['low-low-low']-same['high-high-low']).mean()
        virtual = d.drop('native',level='path').dropna()
        for (path,text),v in d.items():
            details.append(dict(model=key,path=path,text=text,delta=v))
        assert len(virtual)==11
        e = select('ears').reshape(37,10)
        time = select('psola').reshape(37,3)
        rows.append(dict(model=key,**r,tt=(w>0).sum(),ttFour=(w>0).all(2).sum(),
                         ttClear=(w>.10).sum(),ttGap=np.ptp(w,axis=2).mean(),ttContrast=w.mean(),
                         ttLarge=(w[0,3]>0).sum(),dsNative=(d.loc['native']>0).sum(),
                         dsSim=(virtual>0).sum(),dsClear=(virtual>.1).sum(),
                         dsGap=abs(virtual-virtual.index.get_level_values('text').map(d.loc['native']).to_numpy()).mean(),
                         dsChange=d.mean(),dsControl=dsd,words=abs(e[:,1]-e[:,0]).mean(),
                         close=abs(e[:,3]-e[:,0]).mean(),pops=abs(e[:,4]-e[:,0]).mean(),
                         world=abs(e[:,6:8]-e[:,5:6]).mean(),psola=abs(time[:,1:]-time[:,:1]).mean()))
    out = pd.DataFrame(rows).set_index('model')
    for key in ['mic','pitch','size']:
        out[key+'Ratio'] = out[key]/out.contrast
    out['ttRatio'] = out.ttGap/out.ttContrast
    out.to_csv(ROOT/'tracking.csv')
    pd.DataFrame(details).to_csv(ROOT/'dsfd-changes.csv',index=False)
    print(out[['native','sim','tt','dsNative','dsSim','ttContrast','ttRatio']])
    long_checks()


if __name__=='__main__':
    run()
