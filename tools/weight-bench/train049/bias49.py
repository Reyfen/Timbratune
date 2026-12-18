"""Freeze a device offset or candidate weights from one short reference, with a skip control."""
import numpy as np
import pandas as pd
from scipy.special import softmax
from panel47 import inputs,plan,R,K,KEEP,ALL,REPLAY,save
from frames49 import DIR,OLD
from fit49 import Fold,selections
from time49 import pack,predict,rated,read
from profile49 import DESCRIPTOR,learn,apply,corpus
from assess48 import teacher

PRIMARY = 'offset'
METHODS = ['skip','offset-half',PRIMARY,'stability','both','conditional-broad-0.5']


def train(x,fn=predict):
    # Targets are paired score displacements, estimated using this same fold's frozen scorer.
    scores = fn(x.reshape(-1,530)).reshape(*x.shape[:2],3)
    mu = x[:,0,DESCRIPTOR].mean(0)
    sd = x[:,0,DESCRIPTOR].std(0).clip(1.e-4)
    h = ((x[...,DESCRIPTOR]-mu)/sd).clip(-5,5)
    delta = scores-scores[:,:1]
    y = np.concatenate([delta,abs(delta)],axis=2).reshape(-1,6)
    d = len(mu)
    a = h.reshape(-1,d)
    contrasts = (h[:,1:]-h[:,:1]).reshape(-1,d)
    # Anchor native speech near zero and fit changes between the two microphone paths.
    gram = a.T@a+4*h[:,0].T@h[:,0]+contrasts.T@contrasts+len(x)*2.*np.eye(d)
    rhs = a.T@y+contrasts.T@y.reshape(*x.shape[:2],6)[:,1:].reshape(-1,6)
    coef = np.linalg.solve(gram,rhs)
    return dict(mu=mu,sd=sd,coef=coef)


def estimate(ref,params):
    h = ((ref[...,DESCRIPTOR]-params['mu'])/params['sd']).clip(-5,5)
    d = h@params['coef']
    # Retain at least half the equal weights even for apparently unstable candidates.
    weights = .5/3+.5*softmax(-d[...,3:]*10.,axis=-1)
    return d[...,:3].clip(-.2,.2),weights


def modify(p,ref,params):
    delta,w = estimate(ref,params)
    return np.stack([p.mean(-1),(p-.5*delta).mean(-1),(p-delta).mean(-1),
                     (p*w).sum(-1),((p-delta)*w).sum(-1)]).clip(1,7)


def variants(x,ref,params,profile,fn=predict):
    p = fn(x.reshape(-1,530)).reshape(*x.shape[:-1],3)
    q = modify(p,ref,params)
    return np.concatenate([q,apply(x,ref,profile,fn,[METHODS[-1]]).mean(-1)],axis=0)


def rated_check(raw):
    chosen = selections()
    y = raw['y'][KEEP]
    ix = [0,1,4,5,7,8,15,16,19,24,34,41,43,51]
    estimates = np.full((len(METHODS),R,len(KEEP),len(ix)),np.nan)
    for b in range(R*K):
        r,k = divmod(b,K)
        test = plan()[r,KEEP]==k
        tr = KEEP[~test]
        model = Fold(b,chosen)
        assert np.array_equal(model.train,tr)
        def fn(x):
            return model.predict(*np.split(x,[374,410],axis=-1))
        z = corpus(raw,tr)
        params = train(z,fn)
        x = pack(raw)[ALL[KEEP[test]][:,ix]]
        estimates[:,r][:,test] = variants(x,x,params,learn(z),fn)
    assert np.isfinite(estimates).all()
    p = estimates.mean(1)
    ref = read(DIR/'self.npz')
    np.testing.assert_array_equal(ix,ref['paths'])
    for j in [0,-1]:
        np.testing.assert_allclose(p[j],ref['p'][list(ref['methods']).index(METHODS[j])].mean(-1),atol=.00005)
    save(DIR/'bias-rated.npz',p=p,paths=ix,methods=METHODS,keep=KEEP)
    records = []
    for key,v in zip(METHODS,p):
        e = abs(v[:,:2]-y[:,None])
        records.append(dict(id=key,**rated(v[:,:2],y),light=e[y<3.4].mean(),heavy=e[y>=4.6].mean(),
                            room_mae=abs(v[:,6:10]-y[:,None]).mean(),angle_mae=abs(v[:,10:]-y[:,None]).mean()))
    pd.DataFrame(records).to_csv(DIR/'bias-rated.csv',index=False)


def controls(params,profile,raw):
    x = np.stack([pack(read(DIR/f'cal/{i}.npz')).reshape(2,7,530) for i in range(37)])
    ref,data = x[:,0],x[:,1]
    modes = {'stored':ref,'wrong-channel':np.roll(ref,1,axis=1),
             'other-person':np.roll(ref,1,axis=0),'self':data}
    rows,results = [],{}
    for mode,z in modes.items():
        scores = variants(data,z,params,profile)
        results[mode] = scores
        baseline = scores[0,:,:1]
        for key,p in zip(METHODS,scores):
            changes = abs(p[:,1:]-p[:,:1])
            rows.append(dict(mode=mode,id=key,gap=changes.mean(),worst=np.ptp(p,axis=1).mean(),
                             vs_raw=abs(p[:,1:]-baseline).mean(),drift=abs(p[:,:1]-baseline).mean(),
                             close=changes[:,1].mean(),headset=changes[:,2].mean()))
    pd.DataFrame(rows).to_csv(DIR/'bias-external.csv',index=False)
    save(DIR/'bias-external.npz',methods=METHODS,**results)
    x = pack(raw)[REPLAY[-84:]].reshape(3,2,7,2,530)
    s = variants(x,x[:,::-1,:1],params,profile)
    pd.DataFrame([dict(id=m,**teacher(v)) for m,v in zip(METHODS,s)]).to_csv(DIR/'bias-teacher.csv',index=False)


def paired(s):
    # Axes are reference, held-out take and device. Exclude both members of an ordering test.
    different = ~np.eye(6,dtype=bool)
    low,high = np.indices((4,2)).reshape(2,-1)
    high += 4
    ok = different[:,low]&different[:,high]
    d = (s[:,high]-s[:,low])[ok]
    assert d.shape==(32,4)
    return dict(span=np.ptp(s,axis=-1)[different].mean(),correct=(d>0).sum(),contrast=d.mean(),
                worst=np.ptp(s,axis=-1)[different].max())


def personal(params,profile):
    ref = read(DIR/'short.npz')['x']
    data = pack(read(OLD/'private.npz')).reshape(8,4,530)[:6]
    modes = {'stored':ref[:6],'wrong-channel':np.roll(ref[:6],1,axis=1),
             'other-person':ref[6+np.arange(6)%2]}
    rows,results = [],{}
    for mode,z in modes.items():
        scores = variants(np.broadcast_to(data,(6,*data.shape)),z[:,None],params,profile)
        # Diagonal entries were never used in evaluation or training.
        scores[:,np.arange(6),np.arange(6)] = np.nan
        results[mode] = scores
        for key,p in zip(METHODS,scores):
            rows.append(dict(mode=mode,id=key,**paired(p)))
    pd.DataFrame(rows).to_csv(DIR/'bias-personal.csv',index=False)
    save(DIR/'bias-personal.npz',methods=METHODS,**results)


def run(private):
    raw = inputs(True)
    x = corpus(raw,KEEP)
    params = train(x)
    save(DIR/'bias-fit.npz',train=KEEP,**params)
    profile = learn(x)
    if private:
        personal(params,profile)
    controls(params,profile,raw)
    rated_check(raw)


if __name__=='__main__':
    import sys
    run('--private' in sys.argv)
