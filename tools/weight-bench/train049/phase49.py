"""Cross-fit a phase residual, penalizing correction changes on matched speech edits."""
import numpy as np
import pandas as pd
from panel47 import KEEP,R,K,save,plan
from time49 import DIR,OLD,read,rated
from assess48 import actual,controls,teacher
from data47 import PATHS

BASE = 'three-way'
PRIMARY = 'phase-1-1'
VIEWS = {'phase':np.arange(30,66),'raw':np.arange(30,48),'filtered':np.arange(48,66)}
KEYS = [(v,a,b) for v in VIEWS for a in [.25,1.,4.] for b in [0.,.25,1.,4.,16.]]
NAMES = [BASE]+[f'{v}-{a:g}-{b:g}' for v,a,b in KEYS]
# X combines original, microphone copy, WORLD round-trip, F0 changes and envelope shifts.
PATH = [0,1,25,26,27,28,29,30]


def fit(x,residual,view,alpha,consistency):
    ids = VIEWS[view]
    x = x[:,:,ids]
    ref = x[:,:2].reshape(-1,len(ids))
    mu,sd = ref.mean(0),ref.std(0).clip(1.e-6)
    z = ((x-mu)/sd).clip(-4,4)
    a = z[:,:2].reshape(-1,len(ids))
    shift = np.concatenate([z[:,1:2]-z[:,:1],z[:,3:]-z[:,2:3]],axis=1).reshape(-1,len(ids))
    target = residual.ravel()
    offset = target.mean()
    gram = a.T@a+2*alpha*len(ids)*np.eye(len(ids))+consistency*(shift.T@shift)
    beta = np.linalg.solve(gram,a.T@(target-offset))
    return dict(ids=ids,mu=mu,sd=sd,beta=beta,offset=offset)


def correction(x,params):
    z = ((x[...,params['ids']]-params['mu'])/params['sd']).clip(-4,4)
    return (params['offset']+z@params['beta']).clip(-.30,.30)


def predict(x,base,params):
    return (base+correction(x,params)).clip(1,7)


def cross(stack,x):
    y = stack['y']
    out = np.full((len(NAMES),R,len(y),len(PATH)),np.nan)
    out[0] = stack['outer'][:,:,PATH].mean(-1,dtype=float)
    np.testing.assert_array_equal(plan()[:,KEEP],stack['blocks'])
    for r in range(R):
        for k in range(K):
            test = stack['blocks'][r]==k
            assert test.sum()==25
            inner = stack['inner'][r,k,~test].mean(-1,dtype=float)
            residual = y[~test,None]-inner
            assert np.isfinite(residual).all()
            for j,spec in enumerate(KEYS,1):
                model = fit(x[~test],residual,*spec)
                out[j,r,test] = predict(x[test],out[0,r,test],model)
    assert np.isfinite(out).all()
    return out


def evaluate(private=False):
    stack = read(OLD/'stack.npz')
    pulse,edits = [read(DIR/f'{part}/rated.npz') for part in ('pulse','edits')]
    for d in [pulse,edits]:
        np.testing.assert_array_equal(d['ids'],KEEP)
    assert list(edits['labels'])==list(PATHS[25:31])
    x = np.concatenate([pulse['x'],edits['x']],axis=1)
    y = stack['y']
    raw = cross(stack,x)
    mean = raw.mean(1)
    old = mean[0,:,:2]
    former = read(DIR/'evidence.npz')
    np.testing.assert_allclose(mean[NAMES.index('phase-1-0'),:,:2],
                               former['p'][list(former['methods']).index('phase-1-residual')],atol=2.e-6)
    bad = abs(old-y[:,None])>1
    rows = []
    for j,key in enumerate(NAMES):
        p = mean[j,:,:2]
        e = abs(p-y[:,None])
        d = abs(mean[j,:,3:]-mean[j,:,2:3])
        rows.append(dict(id=key,**rated(p,y),light=e[y<3.4].mean(),heavy=e[y>=4.6].mean(),
                         medium=e[abs(y-4)<.6].mean(),long=e[stack['long']].mean(),
                         fixed=((e<=1)&bad).sum(),added=((e>1)&~bad).sum(),
                         old_errors=e[bad].mean(),pitch=d[:,:2].mean(),fixed160=d[:,2].mean(),
                         tract=d[:,3:].mean(),repeat_mae=abs(raw[j,:,:,:2]-y[:,None]).mean()))
    # These coefficients are for external data only. No listener from that dataset is used here.
    models = [fit(x,y[:,None]-old,*spec) for spec in KEYS]
    save(DIR/'phase-fit.npz',train=KEEP,name=PRIMARY,**models[NAMES.index(PRIMARY)-1])
    extras = {'teacher':read(OLD/'external.npz')['context'][-84:,:3],
              'ears':read(OLD/'ears.npz')['context'][:,:3]}
    if private:
        extras['tt'] = read(OLD/'matched.npz')['context'][:,:3].reshape(8,5,4,3)[:,1].reshape(-1,3)
    external = {}
    for corpus,base in extras.items():
        new = read(DIR/f'pulse/{corpus}.npz')['x'].reshape(-1,86)
        q = base.mean(1)
        external[corpus] = np.stack([q,*[predict(new,q,params) for params in models]])
        for row,v in zip(rows,external[corpus]):
            if corpus=='teacher':
                data = teacher(v.reshape(3,2,7,2))
            elif corpus=='ears':
                data = controls(v.reshape(37,10))
            else:
                data = actual(v.reshape(8,4))
            row.update({corpus+'_'+k:j for k,j in data.items()})
    df = pd.DataFrame(rows).set_index('id')
    df.to_csv(DIR/'phase.csv')
    save(DIR/'phase.npz',p=mean,raw=raw,methods=NAMES,keep=KEEP,paths=PATH,**external)
    print(df.iloc[:16][['mae','cost','light','heavy','big','gap','pitch','tract','ears_pitch']].round(4))


if __name__=='__main__':
    import sys
    evaluate('--private' in sys.argv)
