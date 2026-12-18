"""Disagreement and margin diagnostics, with same-coverage references. No probability claims."""
import numpy as np
import pandas as pd
from match410 import paired,ROOT


def records():
    a = pd.read_csv(ROOT/'deliberate.csv').dropna()
    for corpus,path in [('VVD','native'),('VVD','virtual'),('devices','all'),('DSFD','native'),('DSFD','sim')]:
        sub = a[a['set']==corpus]
        if path=='sim':
            sub = sub[sub.path!='native']
        elif path!='all':
            sub = sub[sub.path==path]
        yield corpus+' '+path,False,sub
    z = pd.read_csv(ROOT/'stress.csv').dropna()
    for group in ['VVD','DSFD','devices']:
        sub = z[z.group==group]
        for kind in ['control','against','with']:
            yield group+' '+kind,False,sub[sub.path==kind]
        yield group+' opposed',False,sub[(sub.path=='against')&(sub.st>2)]
    e,t,v = [paired(k) for k in ('ears','psola','teacher')]
    for name in ['world','psola','close','words','pops','pitch','size']:
        d = {}
        for k in ['adjusted','relative','full']:
            w = e[k].reshape(37,10)
            p = t[k].reshape(37,3)
            diff = np.diff(v[k].reshape(3,2,7,2),axis=2)
            d[k] = {'world':w[:,6:8]-w[:,5:6],'psola':p[:,1:]-p[:,:1],
                    'close':w[:,3]-w[:,0],'words':w[:,1]-w[:,0],'pops':w[:,4]-w[:,0],
                    'pitch':diff[:,:,[1,3]],'size':diff[:,:,[0,4]]}[name].ravel()
        yield name,True,pd.DataFrame(d)


def main():
    rows = []
    for group,null,df in records():
        v,b = df.relative.to_numpy(),df.full.to_numpy()
        for limit in [0,.1]:
            agree = (v*b>0)&(np.minimum(abs(v),abs(b))>limit)
            # Retain exactly as many comparisons with largest tracker margin.
            rank = np.argsort(-abs(v),kind='stable')
            top = rank[:agree.sum()]
            rows.append(dict(group=group,control=null,limit=limit,n=len(df),issued=agree.sum(),
                             correct=(v[agree]>0).sum() if not null else None,
                             wrong=(v[agree]<0).sum() if not null else None,
                             marginWrong=(v[top]<0).sum() if not null else None,
                             skippedCorrect=(v[~agree]>0).sum() if not null else None,
                             tracker=(abs(v)>limit).sum(),baseline=(abs(df.adjusted)>limit).sum()))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/'agreement.csv',index=False)
    print(result[(result.limit==0)&~result.control].to_string(index=False))


if __name__=='__main__':
    main()
