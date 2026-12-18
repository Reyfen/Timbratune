"""Count meaningful reversals and compare changes with the same average teacher response."""
import numpy as np
import pandas as pd
from disagree049 import sample,paths,diff,DEST
from relative410 import ROOT,cache,read,teach_metrics
from match410 import paired


def direction():
    t,f,_ = sample()
    np.testing.assert_array_equal(f.id,read('vctk')['id'])
    historical = pd.read_csv(DEST/'disagreements/pairs.csv')
    assert historical.pair.equals(t.pair)
    rows = []
    margins = []
    for key,v in cache(ROOT/'vctk-scores.npz').items():
        f['score'] = v
        m,n = [diff(t,x,['score','st']) for x in paths(f,'023')]
        z = np.array([m.score,n.score]).T
        flip = z.prod(1)<0
        opposed = m.st.to_numpy()>2
        old = historical.legacy_only.to_numpy()
        if key=='adjusted':
            was = flip
            base = z
        for name,use in {'all':np.ones(len(z),bool),'opposed':opposed,'former':old,'hard':old&opposed}.items():
            for threshold in [0,.10,.25,.5]:
                clear = (abs(z)>threshold).all(1)&use
                rows.append(dict(model=key,subset=name,threshold=threshold,n=use.sum(),
                    clear=clear.sum(),flip=(clear&flip).sum(),right=(clear&(z>0).all(1)).sum(),
                    wrong=(clear&(z<0).all(1)).sum(),new=(clear&flip&~was).sum(),
                    mean=z[use].mean(),improved=((z>base+1.e-6).all(1)&use).sum()))
        margins.append(pd.DataFrame(dict(model=key,pair=t.pair,mic1=z[:,0],mic2=z[:,1],legacy_only=old,
                                         opposed=opposed,base1=base[:,0],base2=base[:,1])))
    pd.concat(margins).to_csv(ROOT/'margins.csv',index=False)
    pd.DataFrame(rows).to_csv(ROOT/'reversals.csv',index=False)


def light():
    dev = read('dev')
    d = cache(ROOT/'heldout.npz')
    b = d['adjusted'][:,:2]
    reach = b<3.4
    truth = dev['y'][:,None]<3.4
    rows = []
    for key,v in d.items():
        p = v[:,:2]
        for name,use in {'protected':reach,'rated':np.broadcast_to(truth,reach.shape),
                         'recognized':truth&reach,'missed':truth&~reach}.items():
            delta = (p-b)[use]
            rows.append(dict(model=key,subset=name,n=use.sum(),people=use.any(1).sum(),
                             up=(delta>1.e-6).sum(),down=(delta< -1.e-6).sum(),maxUp=delta.max(),
                             mean=delta.mean(),cross=((p>=3.4)&reach&use).sum(),
                             recovered=((p<3.4)&~reach&use).sum()))
    pd.DataFrame(rows).to_csv(ROOT/'protection.csv',index=False)


def scale():
    table = pd.read_csv(ROOT/'tracking.csv').set_index('model')
    measures = ['pitch','size','mic','contrast','ttGap','ttContrast','words','close','pops','world','psola',
                'dsGap','dsChange','dsControl']
    # Post-hoc diagnostic only. This factor sees the full teacher set. It cannot change a sign.
    matched = table.loc[['adjusted','relative','together','half','full','openPair'],measures].copy()
    gain = matched.contrast.iloc[0]/matched.contrast
    matched = matched.mul(gain,axis=0)
    matched['factor'] = gain
    rows = []
    for key,p in paired('teacher').items():
        t = p.reshape(3,2,7,2)
        for j in range(3):
            rows.append(dict(model=key,teacher=j+1,**teach_metrics(t[j:j+1])))
        if key in gain:
            s = teach_metrics(t*gain[key])
            matched.loc[key,'clear'] = s['clear']
            np.testing.assert_allclose(s['contrast'],matched.loc[key,'contrast'])
    pd.DataFrame(rows).to_csv(ROOT/'by-teacher.csv',index=False)
    matched.to_csv(ROOT/'equal.csv')
    print(matched.round(3).to_string())



def deliberate():
    # Report the actual pitch changes, which can differ even at a nominally fixed pitch.
    from transfer410 import data
    sets = {k:paired(k) for k in ['teacher','tt','dsfd']}
    sets['teacher']['st'] = data('teacher')['x'][:,0]*12
    sets['tt']['st'] = data('tt')['x'][:,0]*12
    ds = pd.read_csv(ROOT/'dsfd.csv')
    sets['dsfd']['st'] = np.log2(ds.hz.to_numpy())*12
    out = []
    for key in ['adjusted','guard','relative','together','half','full','openPair','st']:
        w = np.diff(sets['teacher'][key].reshape(3,2,7,2),axis=2)[:,:,[2,5]]
        tt = sets['tt'][key].reshape(8,4)
        own = tt[4:6,None]-tt[None,:4]
        tab = ds.assign(x=sets['dsfd'][key]).pivot(index=['text','path'],columns='setting',values='x')
        new = tab['low-low-high']-tab['low-low-low']
        for k,row in enumerate(w.reshape(-1,2)):
            for path,x in zip(['native','virtual'],row):
                out.append(('VVD',k//4+1,str(k+1),path,key,x))
        for k,row in enumerate(own.reshape(-1,4)):
            for j,x in enumerate(row):
                out.append(('devices',1,str(k+1),str(j+1),key,x))
        for (text,path),x in new.items():
            out.append(('DSFD',1,text,path,key,x))
    a = pd.DataFrame(out,columns=['set','speaker','attempt','path','estimator','delta'])
    p = a.pivot(index=['set','speaker','attempt','path'],columns='estimator',values='delta').reset_index()
    p.to_csv(ROOT/'deliberate.csv',index=False)
    v = p[p.set=='VVD'].pivot(index='attempt',columns='path')
    q = v['st']['native']
    for group,mask in [('opposed',q>2),('near',abs(q)<=2),('aligned',q< -2)]:
        print(group,mask.sum(),[(k,(v[k][mask]>0).all(1).sum()) for k in ['adjusted','relative']])


if __name__=='__main__':
    direction()
    light()
    scale()
    deliberate()
