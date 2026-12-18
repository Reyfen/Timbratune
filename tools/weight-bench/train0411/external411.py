"""Paired direction, response, channel and synthetic checks at the preselected settings."""
import numpy as np
import pandas as pd
from adaptive411 import ROOT,PREV,train,append,examples,stress,shifted,pair,changes,deliberate
from delta411 import forecast,picks
from freeze import verify


def prepare():
    # Build paired controls with no predictions used to decide which paths to retain.
    def wrap(a,j=-1):
        return append(*a,train(j)[0])
    for j in range(3):
        def person(a):
            return wrap([u.reshape(3,-1,*u.shape[1:])[j] for u in a],j)
        for k,r in deliberate(person(examples('teacher'))).items():
            yield 'VVD',k,j,r
        for kind in ['praat','rubber']:
            for k,r in shifted(person(stress(kind,'VVD'))).items():
                yield 'VVD',kind+'-'+k,j,r
    x = wrap(examples('tt')).reshape(8,4,-1)
    yield 'devices','original',-1,pair(*np.broadcast_arrays(x[None,:4],x[4:6,None]))
    x = wrap(examples('dsfd'))
    df = pd.read_csv(PREV/'dsfd.csv')
    b = df.assign(i=range(len(x))).pivot(index=['path','text'],columns='setting',values='i')
    b = b[['low-low-low','low-low-high']].dropna().astype(int)
    for k,g in [('native',b.loc['native']),('sim',b.drop('native',level='path'))]:
        yield 'DSFD',k,-1,x[g.values]
    for group in ['devices','DSFD']:
        for kind in ['praat','rubber']:
            for k,r in shifted(wrap(stress(kind,group)),group=='devices').items():
                yield group,kind+'-'+k,-1,r
    e = wrap(examples('ears')).reshape(37,10,-1)
    for key,i in [('words',1),('mic',2),('close',3),('pops',4)]:
        yield 'EARS',key,-1,pair(e[:,0],e[:,i])
    for kind,u in [('world',e[:,5:8]),('praat',wrap(examples('psola')).reshape(37,3,-1)),
                   ('rubber',wrap(stress('rubber','ears')).reshape(37,3,-1))]:
        yield 'EARS',kind,-1,pair(u[:,[0,0]],u[:,1:])
    x = wrap(examples('long')).reshape(50,4,2,-1)
    i,j = np.triu_indices(4,1)
    for k,name in enumerate(['native','virtual']):
        yield 'effort',name,-1,pair(x[:,i,k],x[:,j,k])


def main():
    verify()
    rows = []
    for group,path,j,r in prepare():
        ok = np.isfinite(r).all((1,2))
        pred = forecast(r,j)
        rev = forecast(r[:,::-1],j)
        for k,v in pred.items():
            np.testing.assert_allclose(v,-rev[k],atol=1.e-9,equal_nan=True)
        q = pd.DataFrame(pred)
        q['person'] = j
        q['group'] = group
        q['path'] = path
        q['i'] = np.arange(len(r))
        q['step'] = 12*changes(r)[:,0]
        q['valid'] = ok
        rows.append(q)
    z = pd.concat(rows,ignore_index=True)
    z.to_csv(ROOT/'transfer-pairs.csv',index=False)
    ref = pd.read_csv(ROOT/'teacher.csv',index_col='name')
    tr = pd.concat([ref,pd.read_csv(ROOT/'delta.csv',index_col='name')])
    methods = ['adjusted','tracker','full','bounded',*picks()]
    direction,control,local = [],[],[]
    for name in methods:
        scale = tr.at['tracker','contrast']/tr.at[name,'contrast']
        for (group,path),f in z.groupby(['group','path'],sort=False):
            u = f[f.valid]
            v = u[name]
            assert np.isfinite(v).all()
            if group=='EARS' or path.startswith(('pitch','size')):
                control.append(dict(name=name,group=group,path=path,n=len(u),mean=abs(v).mean(),
                                    matched=abs(v).mean()*scale,st=abs(u.step).mean()))
            else:
                d = u[u.step>2]
                direction.append(dict(name=name,group=group,path=path,n=len(u),missing=len(f)-len(u),
                                      right=(v>0).sum(),clear=(v>.10).sum(),mean=v.mean(),matched=v.mean()*scale,
                                      opposed=len(d),oppRight=(d[name]>0).sum(),st=u.step.mean()))
        def get(a,b):
            return z.loc[(z.group==a)&(z.path==b),name].to_numpy()
        native = get('VVD','weight-native')
        vir = get('VVD','weight-virtual')
        a = get('devices','original').reshape(8,4)
        assert ((native>0)&(vir>0)).sum()==tr.at[name,'both']
        local.append(dict(name=name,both=((native>0)&(vir>0)).sum(),four=(a>0).all(1).sum(),
                          tt=(a>0).sum(),range=np.ptp(a,axis=1).mean(),rangeEqual=np.ptp(a,axis=1).mean()*scale,
                          effect=a.mean(),effectEqual=a.mean()*scale,
                          effortBoth=((get('effort','native')>0)&(get('effort','virtual')>0)).sum()))
    directions = pd.DataFrame(direction)
    directions.to_csv(ROOT/'directions.csv',index=False)
    pd.DataFrame(control).to_csv(ROOT/'controls.csv',index=False)
    pd.DataFrame(local).to_csv(ROOT/'devices.csv',index=False)
    print(directions[directions.path.isin(['original','rubber-against','native','sim'])].pivot(
        index=['group','path'],columns='name',values='right').to_string())


if __name__=='__main__':
    main()
