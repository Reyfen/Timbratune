"""Private NumPy replay of the four experts. The local archive includes corpus-derived features."""
from itertools import combinations
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
from scipy.special import expit
from grid import ROOT,save

FILE = ROOT/'file-estimator.npz'
ARMS = {'prior':[0,1],'band':[0,7],'room':[0,8],'measured':[10,11]}


def gram(a,b):
    def one(x,z):
        linear = x@z.T/x.shape[1]
        l = np.mean(x*x,1)[:,None]
        r = np.mean(z*z,1)[None,:]
        return .7*linear+.3*np.exp(linear-.5*(l+r))
    return sum(one(x,y) for x,y in zip(np.split(a,[22,182],1),np.split(b,[22,182],1)))/3


def coefficients(K,precision,y):
    # Intercept unpenalized. The remaining weights share the same kernel and
    # scale as the repeated trial. Full-data checkpoints are for external use only.
    v = np.linalg.solve(K+1.5*np.linalg.inv(precision),np.c_[y,np.ones(len(y))])
    bias = v[:,0].sum()/v[:,1].sum()
    return np.r_[bias,v[:,0]-bias*v[:,1]]


def export():
    import torch
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from networks import fit
    from room_fit import inputs
    from common import weights
    from opposed import laplacian
    torch.set_num_threads(1)
    data,y,long = inputs()
    store = {}
    for tag,cols in ARMS.items():
        labels,length = y.repeat(2),long.repeat(2)
        h = data['reduced'][:,cols].reshape(-1,36)
        z = data['x'][:,cols].reshape(-1,374)
        w = weights(labels,length)
        S = np.diag(w+2.)
        idx = np.arange(len(w))
        S[idx,idx^1] = -2.
        mu,sd = z.mean(0),z.std(0).clip(.01)
        x = ((z-mu)/sd).clip(-5.,5.)
        K = gram(x,x)
        params = dict(x=x,mean=mu,sd=sd,alpha=coefficients(K,S,labels))
        if tag=='prior':
            a,b = np.array(list(combinations(range(len(y)),2))).T
            L = laplacian(len(y),a,b,abs(y[a]-y[b])*6>=1.-1.e-6)
            store['pair'] = coefficients(K,S+4*L,1+6*labels)
        with TemporaryDirectory(dir=ROOT) as folder:
            path = Path(folder)/'branch.npz'
            fit(h,labels,length,np.ones((1,len(h)),bool),'cpu',save=path)
            with np.load(path) as raw:
                params.update({k:raw[k] for k in raw.files})
        store.update({tag+'_'+key:v for key,v in params.items()})
    paths = [0,1,4,5,6,7,8,10,11]
    x = np.concatenate([data['x'],data['reduced']],axis=2)[:,paths].reshape(-1,410)
    choice = np.tile([0,0,0,0,0,1,2,3,3],len(y))
    scaler = StandardScaler().fit(x)
    classifier = LogisticRegression(C=.025,max_iter=400,class_weight='balanced')
    classifier.fit(scaler.transform(x),choice)
    assert np.array_equal(classifier.classes_,np.arange(len(ARMS)))
    save(FILE,**store,route_mu=scaler.mean_,route_sd=scaler.scale_,route_w=classifier.coef_,
         route_b=classifier.intercept_)
    print('Local research weights',FILE.stat().st_size,'bytes')


def infer(z,h):
    assert z.shape==(len(z),374) and h.shape==(len(z),36)
    assert np.isfinite(z).all() and np.isfinite(h).all()
    scores = {}
    with np.load(FILE) as params:
        for tag in ARMS:
            def get(name):
                return params[tag+'_'+name]
            K = gram(((z-get('mean'))/get('sd')).clip(-5,5),get('x'))
            def model(w):
                return K@w[1:]+w[0]
            a = model(get('alpha'))
            if tag=='prior':
                scores['pair'] = model(params['pair'])
            v = ((h-get('mu'))/get('sigma')).clip(-4,4).astype('f')
            for i in [0,2,4]:
                v = v@get('p'+str(i))+get('p'+str(i+1))
                if i<4:
                    v *= expit(v)
            b = expit(v[:,:,3]).mean(0)
            scores[tag] = 1+3*(a+b)
        u = (np.c_[z,h]-params['route_mu'])/params['route_sd']
        idx = (u@params['route_w'].T+params['route_b']).argmax(1)
    scores['index'] = idx
    scores['selected'] = np.column_stack([scores[k] for k in ARMS])[np.arange(len(z)),idx]
    return scores


def verify():
    import torch
    from devices46 import predict
    from room_fit import inputs
    torch.set_num_threads(1)
    # Verify the exported scores on 84 external speech paths. Use both acoustic
    # and source inputs from the independent Berkeley feature cache.
    with np.load(ROOT/'vvd/trials.npz') as raw:
        x = raw['x']
    from teachers_fetch import DIR
    from teachers import STEPS
    from source_features import simplify
    from acoustic import resample
    from confidence_noise import degrade
    import soundfile as sf
    rows = []
    for person in range(1,4):
        for phrase in ['hit','key']:
            for step in STEPS:
                key = f'{person:03d}/{step}/{phrase}.wav'
                v,sr = sf.read(DIR/key,always_2d=True)
                u = resample(v.mean(1),sr,44100)
                for q in [u,degrade(u,'medium',person-1,key,key)]:
                    rows.append(simplify(np.ascontiguousarray(resample(q,44100),float))['reduced'])
    h = np.stack(rows)
    extra = dict(x=x,reduced=h,v032=None,v040=None)
    reference = predict(*inputs(),extra)
    replay = infer(x,h)
    for k in ARMS:
        np.testing.assert_allclose(replay[k],reference[k],atol=.00005)
    np.testing.assert_allclose(replay['selected'],reference['measured_hard'],atol=.00005)
    front = np.diff(replay['pair'].reshape(6,7,2),axis=1).reshape(36,2)
    np.testing.assert_allclose(front,np.load(ROOT/'teachers.npz')['pair'],atol=.00005)
    print('Verified four branches, channel selection and pair estimates on 84 external inputs.')


if __name__=='__main__':
    export()
    verify()
