"""Independent interventions and repeated recordings. No training in this stage."""
import numpy as np
import pandas as pd
from freeze import verify,DEST
from drift410 import dev_correction,fit_external,external
from protect410 import ROOT,cache,read,selected,infer,trials,GUARD,FIRST
from time49 import DIR
from assess48 import actual,controls,teacher
from disagree049 import sample,paths,diff
from external049 import votes,examples,draws


def data(name):
    if name in ['long','psola','dsfd']:
        return cache(ROOT/(name+'.npz'))
    d = read(name)
    if name in ['teacher','tt','ears']:
        d['phase'] = cache(DIR/f'pulse/{name}.npz')['x'].reshape(-1,86)
    else:
        f = ROOT/(name+'-pulse.npz')
        if not f.exists():
            pulse = np.stack([cache(DEST/f'features/{k}.npz')['pulse'] for k in d['id']])
            np.savez(f,id=d['id'],phase=pulse)
        u = cache(f)
        np.testing.assert_array_equal(u['id'],d['id'])
        d['phase'] = u['phase']
    return d


def controls410():
    verify()
    allsets = {name:data(name) for name in ['ears','psola','teacher','tt','dsfd','vctk','libri']}
    preds = {name:infer(d) for name,d in allsets.items()}
    params = fit_external()
    for name,p in preds.items():
        p.update(external(allsets[name],params,name=='vctk'))
        np.savez(ROOT/(name+'-scores.npz'),**p)
        z = p['adjusted']
        assert np.all(p[GUARD][z<3.4]<=z[z<3.4]+1.e-10)
    keys = list(preds['ears'])
    dev = read('dev')
    v = trials()
    v.update(dev_correction())
    rows,ci = [],[]
    cases = pd.read_csv(ROOT/'dsfd.csv')
    t,f,ids = sample()
    np.testing.assert_array_equal(f.id,allsets['vctk']['id'])
    x = examples('libri',verify())['long'].join(votes())
    np.testing.assert_array_equal(x.id,allsets['libri']['id'])
    b = x.bright.values
    i,j = np.where(b[None,:]-b[:,None]>=1.)
    gap = x.st.values[i]-x.st.values[j]
    h = allsets['psola']['x'][:,0].reshape(-1,3)*12
    print('PSOLA check, measured shifts',np.quantile(h[:,1:]-h[:,:1],[.1,.5,.9],axis=0))
    ref = {}
    for key in keys:
        pick = lambda name:preds[name][key]
        scores = v[key].mean(0)
        err = scores[:,:2]-dev['y'][:,None]
        light = dev['y']<3.4
        ear = pick('ears').reshape(37,10)
        time = pick('psola').reshape(37,3)
        w = pick('tt').reshape(8,4)
        te = pick('teacher').reshape(3,2,7,2)
        r = {'model':key,**controls(ear),**actual(w)}
        r.update({'teacher_'+k:v for k,v in teacher(te).items()})
        cases[key] = pick('dsfd')
        contrast = cases.pivot(index=['path','text'],columns='setting',values=key)
        change = contrast['low-low-high']-contrast['low-low-low']
        r.update(dsfd=int((change.loc['native']>0).sum()),
                 dsfdMic=int((change.drop('native',level='path')>0).sum()),dsfdMean=change.mean())
        z = pick('libri')
        book = z[i]>z[j]
        r.update(brightNear=book[abs(gap)<=2].mean(),brightOpposed=book[gap>2].mean(),
                 brightLight=book[(abs(gap)<=2)&(b[j]>=4.5)].mean())
        f['score50'] = pick('vctk')
        x1,x2 = paths(f,'023')
        m,n = [diff(t,x,['score50','st']) for x in (x1,x2)]
        both = (m.score50>0)&(n.score50>0)
        op = m.st>2
        old = pd.read_csv(DEST/'disagreements/pairs.csv')
        assert old.pair.equals(t.pair)
        r.update(both=both.sum(),opposed=both[op].sum(),of28=both[op&old.legacy_only].sum(),
                 flips=((m.score50>0)!=(n.score50>0)).sum(),contrastVCTK=abs(m.score50).mean())
        observations = dict(pitch3=abs(scores[:,3:5]-scores[:,2:3]).mean(1),
                      pitch3Light=abs(scores[light,3:5]-scores[light,2:3]).mean(1),
                      psola=abs(time[:,1:]-time[:,:1]).mean(1),ears5=abs(ear[:,6:8]-ear[:,5:6]).mean(1),
                      mae=abs(err).mean(1),light=abs(err[light]).mean(1),bias=err[light].mean(1),
                      long=abs(err[dev['seconds']>=10]).mean(1),
                      lightMovement=abs(scores[light,:2]-dev['base'][light,:2]).mean(1),
                      micGap=abs(x1.loc[ids,'score50']-x2.loc[ids,'score50']).values,
                      micDev=abs(scores[:,0]-scores[:,1]))
        for metric,a in observations.items():
            r[metric] = a.mean()
            if key=='adjusted':
                ref[metric] = a
            delta = a-ref[metric]
            lo,hi = np.quantile(draws(len(a))@delta/len(a),[.025,.975])
            ci.append(dict(model=key,metric=metric,n=len(a),delta=delta.mean(),lo=lo,hi=hi))
        rows.append(r)
    result = pd.DataFrame(rows).set_index('model')
    result.to_csv(ROOT/'transfer.csv')
    pd.DataFrame(ci).to_csv(ROOT/'intervals.csv',index=False)
    cases.to_csv(ROOT/'dsfd-results.csv',index=False)
    np.savez(ROOT/'heldout.npz',**{k:v[k].mean(0) for k in keys})
    print(result[['pitch3','psola','ears5','micGap','light','opposed','flips','same']].round(4))


if __name__=='__main__':
    controls410()
