"""Explore incremental signal from phase, inverse-filtered pulse shape and within-file changes."""
import numpy as np
import pandas as pd
from panel47 import KEEP,R,K,save,objective,load
from frames49 import DIR,OLD
from time49 import read,rated
from assess48 import actual,controls,teacher
from gates48 import GRADE

VIEWS = {'pulse':np.r_[0:20],'order':np.r_[20:30],'phase':np.r_[30:66],
         'motion':np.r_[66:86],'all':np.arange(86)}
ALPHAS = [.25,1.,4.]
PRIMARY = 'all-1-residual'


def ridge(x,y,u,alpha):
    mu,sd = x.mean(0),x.std(0).clip(1.e-6)
    z = ((x-mu)/sd).clip(-4,4)
    t = ((u-mu)/sd).clip(-4,4)
    target = y-y.mean(0)
    # Normalize Gram matrix by feature count. Each reader contributes two paths.
    beta = np.linalg.solve(z.T@z+2*alpha*x.shape[1]*np.eye(x.shape[1]),z.T@target)
    return y.mean(0)+t@beta


def methods(x,y,base,u,p):
    yield 'three-way',p
    for name,ids in VIEWS.items():
        for alpha in ALPHAS:
            target = np.c_[y,y-base]
            a,b = ridge(x[:,ids],target,u[:,ids],alpha).T
            tag = f'{name}-{alpha:g}-'
            yield tag+'alone',a.clip(1,7)
            yield tag+'quarter',(.75*p+.25*a).clip(1,7)
            yield tag+'residual',(p+b.clip(-.30,.30)).clip(1,7)
            yield tag+'damped',(p+.5*b.clip(-.30,.30)).clip(1,7)


def cross(stack,x):
    y = stack['y']
    out = {}
    for r in range(R):
        for k in range(K):
            test = stack['blocks'][r]==k
            assert test.sum()==25
            base = stack['inner'][r,k,~test].mean(-1,dtype=float)
            p = stack['outer'][r,test,:2].mean(-1,dtype=float)
            for key,est in methods(x[~test].reshape(-1,86),y[~test].repeat(2),base.ravel(),
                                   x[test].reshape(-1,86),p.ravel()):
                if key not in out:
                    out[key] = np.full((R,len(y),2),np.nan)
                out[key][r,test] = est.reshape(-1,2)
    assert all(np.isfinite(v).all() for v in out.values())
    return out


def evaluate(private=False):
    stack = read(OLD/'stack.npz')
    pulse = read(DIR/'pulse/rated.npz')
    assert np.array_equal(pulse['ids'],KEEP)
    x,y = pulse['x'],stack['y']
    z = cross(stack,x)
    mean = {k:v.mean(0) for k,v in z.items()}
    old = mean['three-way']
    target = y[:,None]
    bad = abs(old-target)>1
    assert bad.sum()==7
    rows = []
    for key,p in mean.items():
        err = abs(p-target)
        rows.append(dict(id=key,**rated(p,y),light=err[y<3.4].mean(),heavy=err[y>=4.6].mean(),
                         medium=err[abs(y-4)<.6].mean(),long=err[stack['long']].mean(),
                         fixed=((err<=1)&bad).sum(),added=((err>1)&~bad).sum(),
                         old_errors=err[bad].mean(),repeat_mae=abs(z[key]-target).mean()))
    extras = {'teacher':read(OLD/'external.npz')['context'][-84:,:3],
              'ears':read(OLD/'ears.npz')['context'][:,:3]}
    if private:
        extras['tt'] = read(OLD/'matched.npz')['context'][:,:3].reshape(8,5,4,3)[:,1].reshape(-1,3)
    for corpus,base in extras.items():
        new = read(DIR/f'pulse/{corpus}.npz')['x'].reshape(-1,86)
        estimates = dict(methods(x.reshape(-1,86),y.repeat(2),old.ravel(),new,base.mean(1)))
        for row in rows:
            v = estimates[row['id']]
            if corpus=='teacher':
                data = teacher(v.reshape(3,2,7,2))
            elif corpus=='ears':
                data = controls(v.reshape(37,10))
            else:
                data = actual(v.reshape(8,4))
            row.update({corpus+'_'+k:j for k,j in data.items()})
    df = pd.DataFrame(rows).set_index('id')
    df.to_csv(DIR/'evidence.csv')
    save(DIR/'evidence.npz',p=np.stack(list(mean.values())),methods=list(mean),keep=KEEP)
    v,_ = load()
    votes = v[KEEP]
    leave = (votes.sum(1,keepdims=True)-votes)/3
    data = []
    for i,j in zip(*np.where(bad)):
        low,high = leave[i].min(),leave[i].max()
        data.append(dict(code=f'R{KEEP[i]+1:03d}',path=j,reference=y[i],lo=low,hi=high,
                         votes=' '.join(map(str,sorted(votes[i].astype(int)))),original=old[i,j],
                         other=old[i,1-j],miss_after_any_drop=min(abs(leave[i]-old[i,j])),
                         phase=mean['phase-1-residual'][i,j],pulse=mean['pulse-1-residual'][i,j],
                         revised=mean[PRIMARY][i,j]))
    pd.DataFrame(data).to_csv(DIR/'cases.csv',index=False)
    print(df.loc[['three-way','phase-1-residual','pulse-1-residual',PRIMARY],
                 ['mae','cost','fixed','added','big','old_errors','ears_pitch']].round(4).to_string())


if __name__=='__main__':
    import sys
    evaluate('--private' in sys.argv)
