"""Falsification tests for the exploratory duration blend. Reuse fixed folds and paired paths."""
import numpy as np
import pandas as pd
from panel47 import KEEP,R,K,IX,load,inputs
from combined49 import DIR,OLD,read,mix,rated,NAMES
from phase49 import fit,predict,PATH

LEAD = 'duration+phase-0.25-0.25'
SPEC = ('phase',.25,.25)


def data():
    x = np.concatenate([read(DIR/f'{part}/rated.npz')['x'] for part in ['pulse','edits']],axis=1)
    raw = inputs()
    u = raw['a'][IX[KEEP][:,PATH]]
    seconds = raw['seconds'][KEEP]
    t = np.broadcast_to(np.log1p(seconds[:,None]),x.shape[:2])
    return x,np.concatenate([u[:,:,:4],t[:,:,None]],axis=-1),seconds


def space(train,x):
    mu,sd = train.mean((0,1)),train.std((0,1)).clip(1.e-6)
    z = ((x-mu)/sd).clip(-4,4)
    return np.concatenate([np.ones((*x.shape[:2],1)),z,z*z],axis=2)


def tests():
    a = read(OLD/'stack.npz')
    blend = read(DIR/'combined.npz')
    base = blend['p'][1]
    even = a['outer'][:,:,PATH,2].mean(0,dtype=float)
    x,u,seconds = data()
    y = a['y']
    keys = ['duration','pitch-only','pitch-formants-duration','phase','phase-without-pitch',
            'phase-adjusted']
    estimates = np.full((len(keys),R,len(y),len(PATH)),np.nan)
    rng = np.random.default_rng(491)
    # The same per-speaker priorities across repetitions keep the control assignments correlated.
    count = 500
    random = rng.random((count,len(y)))
    null = np.zeros((count,len(y),2))
    for r in range(R):
        for k in range(K):
            test = a['blocks'][r]==k
            tr = ~test
            inner = a['inner'][r,k,tr].mean(-1,dtype=float)
            residual = y[tr,None]-inner
            orig = a['outer'][r,test][:,PATH].mean(-1,dtype=float)
            estimates[0,r,test] = orig
            for j,dim in [(1,1),(2,5)]:
                h = space(u[tr,:2,:dim],u[:,:,:dim])
                f = h[tr,:2].reshape(-1,h.shape[2])
                coef = np.linalg.solve(f.T@f+np.eye(f.shape[1])*10,f.T@residual.ravel())
                estimates[j,r,test] = (orig+(h[test]@coef).clip(-.3,.3)).clip(1,7)
                adj = np.linalg.solve(f.T@f+np.eye(f.shape[1])*.1,f.T@x[tr,:2].reshape(-1,86))
                z = x-h@adj
                estimates[j+3,r,test] = predict(z[test],orig,fit(z[tr],residual,*SPEC))
            params = fit(x[tr],residual,*SPEC)
            estimates[3,r,test] = predict(x[test],orig,params)
            # Shuffle the entire pair of training residuals within 10-reader pitch neighborhoods.
            # Held-out listener scores are never available to any fit, even in the null conditions.
            ids = params['ids']
            z = ((x[:,:,ids]-params['mu'])/params['sd']).clip(-4,4)
            h = z[tr,:2].reshape(-1,len(ids))
            d = np.concatenate([z[tr,1:2]-z[tr,:1],z[tr,3:]-z[tr,2:3]],axis=1).reshape(-1,len(ids))
            gram = h.T@h+.5*len(ids)*np.eye(len(ids))+.25*d.T@d
            groups = np.argsort(u[tr,0,0]).reshape(10,10)
            perm = random[:,tr][:,groups].argsort(-1)
            members = np.take_along_axis(groups[None],perm,axis=2).reshape(count,-1)
            shuffled = residual[members[:,np.argsort(groups.ravel())]].reshape(count,-1)
            beta = np.linalg.solve(gram,h.T@(shuffled-residual.mean()).T)
            delta = (z[test,:2]@beta).transpose(2,0,1)+residual.mean()
            null[:,test] += (orig[None,:,:2]+delta.clip(-.3,.3)).clip(1,7)/R
    assert np.isfinite(estimates).all()
    result = mix(estimates.mean(1),even,seconds[:,None])
    np.testing.assert_allclose(result[0],base,atol=2.e-6)
    np.testing.assert_allclose(result[3],blend['p'][NAMES.index(LEAD)],atol=2.e-6)
    np.testing.assert_allclose(result[4],blend['p'][-1],atol=2.e-6)
    scores = []
    for key,p in zip(keys,result):
        e = abs(p[:,:2]-y[:,None])
        d = abs(p[:,3:]-p[:,2:3])
        scores.append(dict(id=key,**rated(p[:,:2],y),light=e[y<3.4].mean(),heavy=e[y>=4.6].mean(),
                           medium=e[abs(y-4)<.6].mean(),
                           pitch=d[:,:2].mean(),tract=d[:,3:].mean()))
    table = pd.DataFrame(scores)
    table.to_csv(DIR/'shortcuts.csv',index=False)
    print(table.round(4).to_string(index=False))
    errors = abs(mix(null,even[:,:2],seconds[:,None])-y[:,None]).mean((1,2))
    pd.DataFrame({'mae':errors}).to_csv(DIR/'shuffled.csv',index=False)
    print('Shuffled',np.quantile(errors,[0,.025,.5,.975,1]),(errors<=scores[3]['mae']).sum())


def listeners():
    v,_ = load()
    votes = v[KEEP]
    raw = read(DIR/'combined.npz')
    rng = np.random.default_rng(490911)
    # Resample four votes locally plus speakers, with all methods compared on the identical draws.
    counts = rng.multinomial(4,[.25]*4,size=(10000,len(votes)))
    labels = (counts*votes).sum(-1)/4
    reps = rng.multinomial(len(votes),np.ones(len(votes))/len(votes),size=len(labels))/len(votes)
    data = []
    for k in [0,1,6,7,9,10]:
        p = raw['p'][k,:,:2]
        diff = abs(labels[:,:,None]-p).mean(2)
        obs = (diff*reps).sum(1)
        if k==0:
            control = obs
        if k==1:
            duration = obs
        if k==0:
            continue
        for method,baseline in [('three-way',control),('duration',duration)]:
            d = obs-baseline
            data.append(dict(id=NAMES[k],base=method,median=np.median(d),
                             low=np.quantile(d,.025),high=np.quantile(d,.975),lower=(d<0).mean()))
    pd.DataFrame(data).to_csv(DIR/'listeners.csv',index=False)


if __name__=='__main__':
    tests()
    listeners()
