"""Independent continuous estimates, bounded agreement gates and matched no-legacy ablations."""
import numpy as np
from hybrid049 import read,PATH,VIEWS,ROOT,design

# Equal contribution per speaker. Use actual pitch edits to penalize pitch sensitivity.
def train(x,old,y):
    f = x[:,0,0]
    p = design(x,f.mean(),f.std())
    raw = old[:,0].clip(0,20)
    release = raw-p[:,0]@np.linalg.lstsq(p[:,0],raw,rcond=None)[0]
    # The second output is the old residual expressed on the listener scale.
    target = np.stack([y-y.mean(),release*y.std()/release.std()],axis=1)
    heads = {}
    for view,ids in dict(VIEWS,all=np.arange(1,530)).items():
        v = x[...,ids]
        mu = v[:,:2].mean(axis=(0,1))
        sd = v[:,:2].std(axis=(0,1)).clip(1.e-5)
        z = ((v-mu)/sd).clip(-4,4)
        a = z[:,:2].reshape(-1,len(ids))
        mic = (z[:,1:10]-z[:,:1]).reshape(-1,len(ids))
        pitch = (z[:,11:14]-z[:,10:11]).reshape(-1,len(ids))
        tract = (z[:,14:]-z[:,10:11]).reshape(-1,len(ids))
        gram = a.T@a/2+3*mic.T@mic/9+tract.T@tract/2+.25*len(ids)*np.eye(len(ids))
        rhs = z[:,:2].mean(1).T@target
        change = pitch.T@pitch/3
        for alpha in [0,5,50]:
            beta = np.linalg.solve(gram+alpha*change,rhs)
            # Restore part of the contrast lost through regularization.
            gain = np.clip(y.std()/np.std(z[:,0]@beta[:,0]),1,1.35)
            heads[view+'-'+str(alpha)] = (ids,mu,sd,beta*gain)
    return y.mean(),heads


def infer(x,params):
    bias,heads = params
    results = {}
    for name,(ids,mu,sd,w) in heads.items():
        score = ((x[...,ids]-mu)/sd).clip(-4,4)@w
        score[...,0] += bias
        results[name] = score
    return results


def fuse(base,z):
    out = {}
    for key,v in z.items():
        # Estimate weight directly. Distill the old score into a separate pitch-residual head.
        residual = (v[...,0]-base).clip(-1,1)
        old = v[...,1].clip(-.6,.6)
        agreed = np.sign(residual)*np.minimum(abs(residual),np.maximum(0,np.sign(residual)*2*old))
        for g in [.25,.5,1.]:
            for kind,step in [('solo',residual),('plus',residual+.5*old),('gate',agreed)]:
                out[f'{key}-{kind}-{g:g}'] = (base+g*step).clip(1,7)
    return out


def generate():
    data = read('dev')
    x,old,b,base,y = [data[k] for k in ['x','old','blocks','base','y']]
    predictions = {}
    for r,group in enumerate(b):
        for i in range(5):
            test = group==i
            assert test.sum()==25
            models = train(x[~test],old[~test],y[~test])
            q = infer(x[test][:,PATH],models)
            for k,v in q.items():
                predictions.setdefault(k,np.zeros((*base.shape,2)))[test] += v/len(b)
        print('Cross-fit',r+1,flush=True)
    params = train(x,old,y)
    for key in ['dev','vctk','libri','ears','tt','teacher']:
        d = read(key)
        q = predictions if key=='dev' else infer(d['x'],params)
        np.savez(ROOT/(key+'-heads.npz'),**q)
        values = fuse(d['base'],q)
        def append(name,z):
            orig = read(name+'-pred')
            orig.update(z)
            np.savez(ROOT/(name+'-pred.npz'),**orig)
        if key=='dev':
            append('edit',values)
            values = {k:v[:,:2] for k,v in values.items()}
        append(key,values)


if __name__=='__main__':
    generate()
