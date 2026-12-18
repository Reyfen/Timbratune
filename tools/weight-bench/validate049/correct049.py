"""Learn a correction for listener residuals or just cancel channel motion. Test with and without 0.3.2."""
import numpy as np
from freeze import OUT
from hybrid049 import read,PATH,VIEWS,ROOT
from time49 import DIR,OLD,read as cache
from panel47 import KEEP
from combined49 import model,adjusted,mix
from phase49 import PATH as HISTORICAL

VARS = {'source':VIEWS['source'],'embedding':VIEWS['embedding'],
        'spectrum':VIEWS['spectrum'],'low':np.arange(22)}
GAINS = [.5,1.]


def legacy(name,d):
    if name=='dev':
        v = np.stack([cache(OUT/f'weight046/light-study/interventions/{i}.npz')['v032'][:6] for i in KEEP])
        return np.c_[d['old'],v]
    if name=='teacher':
        return np.array([cache(OUT/f'weight046/vvd/measure/{i}-{word}-{j}-{c}.npz')['release']
                         for i in range(1,4) for word in ('hit','key') for j in range(7) for c in range(2)])
    return d['old']


def basis(x,old):
    return np.concatenate([x,old.clip(0,20)[...,None]],axis=-1)


def fit(x,y,p):
    # The average error and the mic change are two separate targets.
    # Inner predictions have seen neither the outer test speakers nor the row they predict.
    res = y-p.mean(1)
    move = p[:,0]-p[:,1]
    result = {}
    for key,ids in VARS.items():
        for include in [False,True]:
            idx = np.r_[ids,530] if include else ids
            u = x[...,idx]
            mu = u[:,:2].mean((0,1))
            sd = u[:,:2].std((0,1)).clip(1.e-5)
            z = ((u-mu)/sd).clip(-4,4)
            # Equalize influence of a single dB measurement and a multi-dimensional view.
            if include:
                z[...,-1] *= np.sqrt(len(ids))
            a = z[:,:2].mean(1)
            d = z[:,1]-z[:,0]
            m = (z[:,2:10]-z[:,:1]).reshape(-1,len(idx))
            g = (z[:,11:]-z[:,10:11]).reshape(-1,len(idx))
            gram = a.T@a+m.T@m/8+g.T@g/5+len(idx)*np.eye(len(idx))
            for w in [1,6]:
                beta = np.linalg.solve(gram+w*d.T@d,np.c_[a.T@res,w*d.T@move])
                result[f'{key}-{w}-'+('old' if include else 'plain')] = (idx,mu,sd,beta,include)
    return result


def apply(x,params):
    values = {}
    for key,(idx,mu,sd,beta,include) in params.items():
        v = ((x[...,idx]-mu)/sd).clip(-4,4)
        if include:
            v[...,-1] *= np.sqrt(len(idx)-1)
        values[key] = v@beta
    return values


def combine(p,z):
    out = {}
    for name,q in z.items():
        for kind,b in [('cancel',q[...,1]),('residual',q.sum(-1))]:
            for g in GAINS:
                out[f'{kind}-{name}-{g:g}'] = (p+g*b.clip(-.3,.3)).clip(1,7)
    return out


def reconstruct(d,stack,pulse,r,k,test):
    train = ~test
    f = d['x'][:,PATH,0]
    inner = stack['inner'][r,k,train].mean(-1,dtype=float)
    residual = d['y'][train,None]-inner
    params = model(pulse[train],f[train],residual)
    outer = stack['outer'][r,test][:,HISTORICAL]
    base = outer.mean(-1,dtype=float)
    p = adjusted(pulse[test],f[test],base,params)
    return mix(p,outer[...,2],d['seconds'][test,None]),inner


def generate():
    data = read('dev')
    stack = cache(OLD/'stack.npz')
    pulse = np.concatenate([cache(DIR/f'{name}/rated.npz')['x'] for name in ['pulse','edits']],axis=1)
    np.testing.assert_array_equal(stack['blocks'],data['blocks'])
    x = basis(data['x'],legacy('dev',data))
    y = data['y']
    pred = {}
    ref = np.zeros((10,*data['base'].shape))
    for r,group in enumerate(data['blocks']):
        for k in range(5):
            test = group==k
            ref[r,test],inner = reconstruct(data,stack,pulse,r,k,test)
            params = fit(x[~test],y[~test],inner)
            for key,v in apply(x[test][:,PATH],params).items():
                pred.setdefault(key,np.zeros((*ref.shape,2)))[r,test] = v
    np.testing.assert_allclose(ref.mean(0),data['base'],atol=2.e-6)
    np.savez(ROOT/'rounds.npz',adjusted=ref,**pred)
    params = fit(x,y,stack['outer'][:,:,:2].mean((0,3),dtype=float))
    for name in ['dev','tt','ears','vctk','libri','teacher']:
        d = read(name)
        old = legacy(name,d)
        if name=='dev':
            z = {k:v.mean(0) for k,v in pred.items()}
        else:
            z = apply(basis(d['x'],old),params)
        values = combine(d['base'],z)
        def append(key,q):
            v = read(key+'-pred')
            v.update(q)
            np.savez(ROOT/(key+'-pred.npz'),**v)
        if name=='dev':
            append('edit',values)
            values = {k:v[:,:2] for k,v in values.items()}
        append(name,values)
    print('Reconstructed all ten repeats. Added',len(values),'checks.')


if __name__=='__main__':
    generate()
