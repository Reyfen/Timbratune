"""Learn a signed difference from the same person's deliberate steps, with control changes."""
import numpy as np
import pandas as pd
from scipy.linalg import solve
from transfer410 import data
from nuisance410 import ROOT,cache,development,read

# The only intended weight changes in the seven-step exercise are steps 3 and 6.
WEIGHT = [2,5]
PITCH = [1,3]
SIZE = [0,4]
VIEWS = dict(shape=np.arange(374,530),timing=np.arange(530,616),
             spectrum=np.arange(1,182),source=np.arange(374,616),broad=np.r_[1:182,374:616])
TARGET = .6
AMOUNT = [.25,.5,1.]


def design(z):
    return np.c_[z['x'],z['phase']]


def learn(teacher,controls):
    # All rows for a held-out teacher, including all nuisance steps and simulated copies,
    # have been excluded before this function is called.
    models = {}
    for key,ids in VIEWS.items():
        a = controls[...,ids]
        mu = a[:,0].mean(0)
        sd = a[:,0].std(0).clip(1.e-5)
        z = ((a-mu)/sd).clip(-4,4)
        t = ((teacher[...,ids]-mu)/sd).clip(-4,4)
        step = np.diff(t,axis=2)
        def rows(v):
            return v.reshape(-1,len(ids))
        weight = rows(step[:,:,WEIGHT])
        other = rows(step[:,:,PITCH+SIZE])
        nuisance = np.concatenate([rows(z[:,1]-z[:,0]),rows(z[:,3:5]-z[:,2:3]),rows(z[:,6:]-z[:,2:3])])
        def gram(v):
            return (v.T@v)/len(v)
        penalty = gram(nuisance)+gram(rows(t[...,0,:]-t[...,1,:]))
        for reg in [.1,1.,10.]:
            matrix = gram(weight)+gram(other)+reg*penalty+np.eye(len(ids))*.025*len(ids)
            beta = solve(matrix,weight.mean(0)*TARGET,assume_a='pos')
            models[f'{key}-{reg:g}'] = (ids,mu,sd,beta)
    return models


def predict(x,models):
    q = {k:((x[...,ids]-mu)/sd).clip(-4,4)@beta for k,(ids,mu,sd,beta) in models.items()}
    for reg in [.1,1.,10.]:
        q[f'mean-{reg:g}'] = np.mean([q[f'{k}-{reg:g}'] for k in ['source','spectrum']],axis=0)
    return q


def mix(b,learned):
    # A single scalar per take is only an intermediate. Subtract the two estimates.
    # This ensures exact sign reversal when input order is swapped.
    result = {'adjusted':b}
    for key,v in learned.items():
        for alpha in AMOUNT:
            result[f'{key}_{alpha:g}'] = (1-alpha)*b+alpha*v
    return result


def teach_metrics(q):
    d = np.diff(q,axis=2)
    a = d[:,:,WEIGHT]
    pitch = abs(d[:,:,PITCH]).mean()
    size = abs(d[:,:,SIZE]).mean()
    gap = abs(a[...,1]-a[...,0]).mean()
    # Selection is on teacher controls alone. A collapsed function incurs the target cost.
    score = abs(a-TARGET).mean()+.5*(pitch+size)+.5*gap
    return dict(native=(a[...,0]>0).sum(),sim=(a[...,1]>0).sum(),both=(a>0).all(-1).sum(),
                clear=(a>.10).all(-1).sum(),contrast=a.mean(),pitch=pitch,size=size,mic=gap,loss=score)


def run():
    d = development()
    controls = np.concatenate([d['x'],d['pulse']],axis=-1)
    raw = data('teacher')
    teach = design(raw).reshape(3,2,7,2,616)
    loo = {}
    for j in range(3):
        model = learn(teach[np.arange(3)!=j],controls)
        for k,q in predict(teach[j],model).items():
            loo.setdefault(k,np.full(teach.shape[:-1],np.nan))[j] = q
    values = mix(raw['base'].reshape(3,2,7,2),loo)
    assert np.isfinite(list(values.values())).all()
    results = pd.DataFrame([dict(name=k,**teach_metrics(q)) for k,q in values.items()]).set_index('name')
    # Among mixtures that retain the original direction count on both paths,
    # minimize the combined contrast and nuisance loss. Keep a comparator even on failure.
    ref = results.iloc[0]
    valid = results.iloc[1:].query('native>=@ref.native & sim>=@ref.sim & both>=@ref.both')
    chosen = (valid if len(valid) else results.iloc[1:]).loss.idxmin()
    results.to_csv(ROOT/'relative.csv')
    (ROOT/'relative.txt').write_text(chosen,encoding='utf-8')
    np.savez(ROOT/'relative-teacher.npz',**values)
    models = learn(teach,controls)
    np.savez(ROOT/'relative-models.npz',**{k+'_'+str(i):u for k,r in models.items() for i,u in enumerate(r)})
    print('Candidates clearing count checks',len(valid),'reporting',chosen)
    print(results.loc[['adjusted',chosen]].round(3).to_string())


def relative(d):
    params = cache(ROOT/'relative-models.npz')
    models = {k[:-2]:tuple(params[k[:-2]+'_'+str(i)] for i in range(4)) for k in params if k.endswith('_0')}
    return mix(d['base'],predict(design(d),models))


if __name__=='__main__':
    run()
