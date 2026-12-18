"""Label-free estimates of channel-induced feature shifts. The profile is one speech measurement."""
import numpy as np
from scipy.linalg import solve
from panel47 import inputs, IX, ALL, KEEP, R, K, plan, save, REMOVED, REPLAY
from frames49 import DIR, OLD
from fit49 import Fold, selections
from time49 import pack, predict, rated, read
from assess48 import actual,teacher
import pandas as pd

# Retain a large weight on the unmodified recording. Use neither listener votes nor pitch as inputs.
TRAIN = [0,1,4,5,6,7,8,9,10,11]
DESCRIPTOR = np.r_[22:182,410+np.array([11,12,13,18,20,23])]
# Mel mean and spread only, or all features except pitch, or the two source views only.
MASKS = {'spectrum':np.arange(22,182),'broad':np.arange(1,530),'source':np.arange(374,530)}
METHODS = ['skip']+[f'{name}-{mask}-{mix:g}' for name in ['shared','conditional']
                  for mask in MASKS for mix in [.5,1.]]
PRIMARY = 'shared-spectrum-0.5'


def learn(x):
    """Predict deviations of colored features from the original recording in the same take."""
    assert x.ndim==3 and x.shape[1:]==(len(TRAIN),530)
    mu = x[:,0].mean(0)
    sd = x[:,0].std(0).clip(1.e-4)
    a = ((x-mu)/sd).clip(-6,6)[:,:,DESCRIPTOR]
    delta = ((x-x[:,:1])/sd).clip(-6,6)
    # Template offsets discourage learning a prior on the current voice's absolute weight.
    shared = (delta.sum(0,keepdims=True)-delta)/(len(x)-1)
    target = np.concatenate([shared,delta],axis=2)
    w = np.ones(len(TRAIN))
    w[0] = 5
    basis = np.concatenate([a,np.ones((*a.shape[:2],1))],axis=2).reshape(-1,len(DESCRIPTOR)+1)
    wt = np.tile(w,len(x))
    penalty = np.eye(basis.shape[1])*len(x)*2.
    penalty[-1,-1] = 0.
    lhs = (basis.T*wt)@basis+penalty
    coeff = solve(lhs,(basis.T*wt)@target.reshape(len(basis),-1),assume_a='pos')
    return dict(mu=mu,sd=sd,coeff=coeff)


def profile(x,params):
    mu,sd = params['mu'],params['sd']
    a = ((x-mu)/sd).clip(-6,6)[...,DESCRIPTOR]
    h = np.concatenate([a,np.ones((*a.shape[:-1],1))],axis=-1)
    # Cap estimated changes to avoid extreme extrapolation from clipped or noisy references.
    change = (h@params['coeff']).reshape(*a.shape[:-1],2,530).clip(-3,3)*sd
    return change


def adjust(x,delta,method):
    if method=='skip':
        return x
    mode,mask,mix = method.split('-')
    u = x.copy()
    ids = MASKS[mask]
    z = delta[...,int(mode=='conditional'),:]
    u[...,ids] -= float(mix)*z[...,ids]
    return u


def apply(x,reference,params,fn=predict,methods=METHODS):
    assert x.shape[-1]==530
    d = profile(reference,params)
    # Keep one 3-way estimate per rule, with an independent channel decision after adjustment.
    raw = np.stack([adjust(x,d,k) for k in methods])
    out = fn(raw.reshape(-1,530)).reshape(len(methods),*x.shape[:-1],3)
    return out


def corpus(raw,tr):
    return pack(raw)[IX[tr][:,TRAIN]]


def listener_check(raw):
    chosen = selections()
    y = raw['y'][KEEP]
    # The rated speakers have one utterance. This is a self-estimate only.
    paths = [0,1,4,5,7,8,15,16,19,24,34,41,43,51]
    estimates = np.full((len(METHODS),R,len(KEEP),len(paths),3),np.nan,dtype='f')
    for b in range(R*K):
        r,k = divmod(b,K)
        model = Fold(b,chosen)
        test = plan()[r,KEEP]==k
        tr = KEEP[~test]
        assert np.array_equal(tr,model.train)
        params = learn(corpus(raw,tr))
        x = pack(raw)[ALL[KEEP[test]][:,paths]]
        def fn(x):
            return model.predict(*np.split(x,[374,410],axis=-1))
        estimates[:,r][:,test] = apply(x,x,params,fn)
        if b%10==9:
            print(b+1,'of 50 calibration tests',flush=True)
    assert np.isfinite(estimates).all()
    prev = read(OLD/'stack.npz')['outer']
    np.testing.assert_allclose(estimates[0],prev[:,:,paths],atol=5.e-5)
    pv = estimates.mean(1,dtype=float)
    values = pv.mean(-1)
    save(DIR/'self.npz',p=pv,methods=METHODS,keep=KEEP,paths=paths)
    rows = []
    for key,p in zip(METHODS,values):
        e = abs(p[:,:2]-y[:,None])
        rows.append(dict(id=key,**rated(p[:,:2],y),light=e[y<3.4].mean(),heavy=e[y>=4.6].mean(),
                         medium=e[abs(y-4)<.6].mean(),rooms=abs(p[:,6:10]-p[:,:1]).mean(),
                         angles=abs(p[:,10:]-p[:,:1]).mean(),close=abs(p[:,2]-p[:,0]).mean(),
                         room_mae=abs(p[:,6:10]-y[:,None]).mean(),
                         angle_mae=abs(p[:,10:]-y[:,None]).mean()))
    pd.DataFrame(rows).to_csv(DIR/'self.csv',index=False)


def controls(params):
    from calfiles49 import PROFILES
    cache = [read(DIR/f'cal/{i}.npz') for i in range(37)]
    assert all(list(item['labels'])==PROFILES for item in cache)
    a = np.stack([pack(v).reshape(2,len(PROFILES),530) for v in cache])
    ref,x = a[:,0],a[:,1]
    designs = {'stored':ref,'self':x,'other-person':np.roll(ref,1,axis=0),
               'wrong-channel':np.roll(ref,1,axis=1)}
    records,values = [],{}
    for case,z in designs.items():
        scores = apply(x,z,params).mean(-1)
        values[case] = scores
        baseline = scores[0,:,:1]
        for key,p in zip(METHODS,scores):
            changes = abs(p[:,1:]-p[:,:1])
            gaps = changes.mean(0)
            rows = {k:v for k,v in zip(PROFILES[1:],gaps)}
            records.append(dict(mode=case,id=key,gap=changes.mean(),max_span=np.ptp(p,axis=1).mean(),
                                vs_raw=abs(p[:,1:]-baseline).mean(),drift=abs(p[:,:1]-baseline).mean(),
                                between=p[:,0].std(),**rows))
    old = read(OLD/'ears.npz')['context'].reshape(37,10,25)
    np.testing.assert_allclose(values['stored'][0,:,:2],old[:,[0,2],:3].mean(2),atol=.00005)
    save(DIR/'profiles.npz',methods=METHODS,profiles=PROFILES,**values)
    pd.DataFrame(records).to_csv(DIR/'calibration.csv',index=False)


def real(params):
    # First ten seconds serve as a personal voice profile. Never use them in the target windows.
    w = np.stack([pack(read(OLD/f'windows/{i}.npz')).reshape(3,4,530) for i in range(8)])
    self_take = w[:,:1]
    files = pack(read(OLD/'private.npz'))
    # For each of the six attempts, profile from the other five on the same input device.
    other = files.reshape(8,4,530).copy()
    other[:6] = (other[:6].sum(0)-other[:6])/5
    modes = {'first':(w[:,1:],self_take),'later-self':(w[:,1:],w[:,1:]),
             'other-attempts':(files.reshape(8,1,4,530),other[:,None]),
             'current':(files.reshape(8,1,4,530),files.reshape(8,1,4,530))}
    records = []
    for label,(x,z) in modes.items():
        scores = apply(x,z,params).mean(-1)
        for key,p in zip(METHODS,scores):
            s = p[:6]
            # Always score the same speaker's six attempts. Other speakers have no alternate attempt.
            pairs = s[4:6,None]-s[None,:4]
            records.append(dict(mode=label,id=key,span=np.ptp(s,axis=-1).mean(),
                                correct=(pairs>0).mean(),contrast=pairs.mean(),
                                preferred=(s[4:6,None]>s[None,:2]).mean(),
                                high_large=(s[4]>s[3]).mean()))
    pd.DataFrame(records).to_csv(DIR/'personal.csv',index=False)


def teachers(raw,params):
    ids = REPLAY[-84:]
    x = pack(raw)[ids].reshape(3,2,7,2,530)
    weights = []
    for label,ref in [('current',x),('previous-phrase',x[:,::-1,:1])]:
        for key,p in zip(METHODS,apply(x,ref,params).mean(-1)):
            weights.append(dict(mode=label,id=key,**teacher(p)))
    pd.DataFrame(weights).to_csv(DIR/'teacher-cal.csv',index=False)


def main():
    import sys
    raw = inputs(True)
    params = learn(corpus(raw,KEEP))
    save(DIR/'profile-fit.npz',train=KEEP,**params)
    if '--external-only' not in sys.argv:
        listener_check(raw)
    teachers(raw,params)
    if '--private' in sys.argv:
        real(params)
    if '--skip-controls' not in sys.argv:
        controls(params)


if __name__=='__main__':
    main()
