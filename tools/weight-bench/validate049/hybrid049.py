"""Audio-only hybrids. All fitted terms use only development speakers."""
import numpy as np
from frames032 import ROOT

# Dev has original, nine microphone paths, then roundtrip, three pitch and two tract edits.
PATH = [0,1,10,11,12,13,14,15]
VIEWS = {'source':np.arange(374,530),'spectrum':np.arange(1,182),
         'embedding':np.arange(182,374),'combined':np.r_[1:182,374:530]}
SCALES = [.05,.10,.20,.35]


def read(label):
    with np.load(ROOT/f'{label}.npz') as raw:
        return dict(raw)


def design(x,mu,sd):
    f = ((x[...,0]-mu)/sd).clip(-3,3)
    return np.stack([np.ones_like(f),f,f*f],axis=-1)


def fit(x,old):
    # The reference is the original release score with the average pitch trend removed.
    # No target listener annotations, VCTK waves, or independent readers are used.
    f = x[:,0,0]
    p = design(x,f.mean(),f.std())
    raw = old[:,0].clip(0,20)
    slope = np.linalg.lstsq(p[:,0],raw,rcond=None)[0]
    target = raw-p[:,0]@slope
    target /= target.std()
    models = {}
    for key,ids in VIEWS.items():
        v = x[...,ids]
        # Remove the fitted quadratic pitch trend on training originals. Penalize score
        # changes across the nine channels plus edited vs round-tripped speech.
        trend = np.linalg.lstsq(p[:,0],v[:,0],rcond=None)[0]
        u = v-p@trend
        sd = u[:,0].std(axis=0).clip(1.e-5)
        z = (u/sd).clip(-4,4)
        a = z[:,0]
        m = (z[:,1:10]-z[:,:1]).reshape(-1,len(ids))
        t = (z[:,11:]-z[:,10:11]).reshape(-1,len(ids))
        gram = a.T@a+.5*len(ids)*np.eye(len(ids))
        penalty = m.T@m/9+t.T@t/5
        for strength in [0,3,30]:
            w = np.linalg.solve(gram+strength*penalty,a.T@target)
            models[f'{key}-{strength}'] = (ids,trend,sd,w)
    return f.mean(),f.std(),slope,models


def apply(x,fit_params):
    mu,sd,slope,models = fit_params
    p = design(x,mu,sd)
    out = {'expected':p@slope,'pitch':p[...,1]}
    for key,(ids,trend,scale,w) in models.items():
        out[key] = ((x[...,ids]-p@trend)/scale).clip(-4,4)@w
    return out


def candidates(base,old,z):
    result = {'adjusted':base}
    if old is not None:
        # Project onto the historical display scale. Fall back on invalid individual readings.
        rel = np.interp(old,[0,10,12.5,20],[1,3.4,4.6,7])
        ok = (old>=0)&(old<20)
        for g in [.025,.05,.1,.2,.4]:
            result[f'raw-{g:g}'] = base+g*np.where(ok,rel-base,0.)
            result[f'delta-{g:g}'] = base+g*np.where(ok,np.tanh((old-z['expected'])/3),0.)
    trend = np.tanh(z['pitch'])
    for g in SCALES:
        result[f'pitch-{g:g}'] = base+g*trend
    for name,q in z.items():
        if name in ['pitch','expected']:
            continue
        r = np.tanh(q)
        for g in SCALES:
            result[f'{name}-{g:g}'] = base+g*r
            result[f'{name}-{g:g}-pitch'] = base+g*(r+trend)
        # Negative control. Test whether the old sign even transfers after removing pitch.
        result[name+'-reverse'] = base-.1*r
    return {k:v.clip(1,7) for k,v in result.items()}


def generate():
    data = read('dev')
    x,old,b,base = [data[k] for k in ['x','old','blocks','base']]
    predictions = {}
    assert b.shape==(10,125)
    for group in b:
        for i in range(5):
            test = group==i
            assert test.sum()==25
            models = fit(x[~test],old[~test])
            q = apply(x[test][:,PATH],models)
            for k,v in q.items():
                predictions.setdefault(k,np.zeros_like(base))[test] += v/len(b)
    params = fit(x,old)
    np.savez(ROOT/'heldout.npz',**predictions)
    for key in ['dev','vctk','libri','ears','tt','teacher']:
        d = read(key)
        dev = key=='dev'
        q = predictions if dev else apply(d['x'],params)
        b = d['base']
        v = d.get('old')
        if dev:
            b,v,q = b[:,:2],v[:,:2],{k:y[:,:2] for k,y in q.items()}
        preds = candidates(b,v,q)
        if dev:
            edit = candidates(d['base'],None,predictions)
            np.savez(ROOT/'edit-pred.npz',**edit)
        assert np.isfinite(list(preds.values())).all()
        np.savez(ROOT/(key+'-pred.npz'),**preds)
        print(key,len(preds),b.shape)


if __name__=='__main__':
    generate()
