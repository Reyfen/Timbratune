"""Shared public inputs, speaker splits and scoring for the 0.4.4 experiments."""
from pathlib import Path
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parents[1]
OUT = BASE/'obj'
ROOT = OUT/'weight044'
OLD = OUT/'weight043'
BANDS = [.4,.6]
LABELS = ['light','middle','heavy']
CASES = ['clean','words','medium','close','pops','resynth','low','high','softer','brighter']


def features(name='read'):
    ids = {'read':range(130),'sing':range(1,7),'controls':range(71,108)}[name]
    records = []
    for i in ids:
        with np.load(ROOT/name/f'{i}.npz') as f:
            records.append({k:f[k] for k in f.files})
    result = {}
    for key in records[0]:
        z = np.stack([r[key] for r in records])
        if name=='sing':
            z = z.transpose(1,0,2).reshape(22,2,6,-1).transpose(0,2,1,3)
        result[key] = z.reshape(-1,z.shape[-1]).astype(float)
    result['source'] = np.c_[result['reduced'], result['detail']]
    result['half'] = np.c_[result['partial'], result['detail']]
    return result


def speech():
    f = features()
    df = pd.read_csv(OUT/'vi.tsv',sep='\t')
    assert df.wav_path.map(lambda k:Path(k).stem.split('_')[0]).nunique()==len(df)==130
    def votes(key):
        return df[key].str.split('-',expand=True).astype(float).to_numpy()
    y = (7.-votes('thick-thin').mean(1))/6
    g = 8.-votes('m-f').mean(1)
    with np.load(OUT/'kit-build/WeightLab/data/corpus.npz') as data:
        assert np.allclose(data['y'][264:524],y.repeat(2))
        long = data['seconds'][264:524:2]>=10
        folds = data['fold'][264:524:2]
    with np.load(OLD/'matrix.npz') as data:
        x = data['x'][:260,:374].astype(float)
    # Earlier natural path went straight to 16 kHz. Here both pass through 44.1 kHz.
    a,b = x[:,182:],f['original_cam']
    cosine = (a*b).sum(1)/np.linalg.norm(a,axis=1)/np.linalg.norm(b,axis=1)
    assert cosine.min()>.998 and np.allclose(a[1::2],b[1::2],atol=1.e-4)
    f.update(aux=x[:,:22],mel=x[:,22:182],cam=x[:,182:],acoustic=x)
    # P = median voiced F0. S = reciprocal normalized F2/F3 geometric mean,
    # an acoustic approximation of resonance size. No anatomical interpretation.
    f['ps'] = np.c_[f['frames'][:,1], np.sqrt(1500*2500/(x[:,2]*x[:,3]))]
    assert np.isfinite(f['ps']).all()
    return f,y,g,long,folds


def partitions(folds,n=10):
    rng = np.random.default_rng(43300)
    for r in range(n):
        group = folds if r==0 else rng.permutation(np.arange(len(folds))%5)
        for k in range(5):
            tr = np.flatnonzero(np.repeat(group!=k,2))
            te = np.flatnonzero(np.repeat(group==k,2))
            assert not np.intersect1d(tr//2,te//2).size
            yield r,k,tr,te


def metrics(y,score,long):
    pred = np.digitize(score,BANDS)
    label = np.digitize(y,BANDS)
    recall = [(pred[label==j]==j).mean() for j in range(3)]
    hit = pred==label
    return dict(right=hit.sum(), balanced=np.mean(recall)*100, light=hit[label==0].sum(),
                false_light=((pred==0)&(label!=0)).sum(), heavy=hit[label==2].sum(),
                opposite=(abs(pred-label)==2).sum(), long=hit[long].sum(),
                mae=6*abs(score-y).mean(), miss1=(6*abs(score-y)>1).sum())


def report(name,preds,y,long):
    rows = []
    for key,p in preds.items():
        assert p.shape==(260,) and np.isfinite(p).all()
        pair = np.digitize(p,BANDS).reshape(-1,2)
        for j in range(2):
            rows.append(dict(model=key,mic=j,changes=(pair[:,0]!=pair[:,1]).sum(),
                             **metrics(y,p[j::2],long)))
    df = pd.DataFrame(rows)
    df.to_csv(ROOT/(name+'.csv'),index=False,float_format='%.6f')
    np.savez(ROOT/(name+'.npz'),**preds)
    print(df[df.mic==0].round(3).to_string(index=False),flush=True)


def normalized(x,tr):
    return ((x-x[tr].mean(0))/x[tr].std(0).clip(.01)).clip(-5.,5.)


def kernel(x,tr):
    a = normalized(x,tr)
    lin = (a @ a.T)/a.shape[1]
    d = np.diag(lin)
    return .7*lin + .3*np.exp(lin-.5*(d[None,:]+d[:,None]))


def weights(y,long):
    zone = np.digitize(y,BANDS)
    w = len(zone)/(3*np.bincount(zone)[zone])
    w *= np.where(long,1.,.8)
    return w/w.mean()


def ridge(K,tr,te,target,w,penalty=1.5):
    """Same paired-channel penalty, weighting and intercept as 0.4.3."""
    n = len(tr)
    assert np.array_equal(tr[::2]+1,tr[1::2])
    # Analytic inverse of diag(w)+2*[1,-1;-1,1] for each paired voice.
    assert np.array_equal(w[::2],w[1::2])
    cov = np.diag(1./w)
    mic = 2./(w*(w+4.))
    ids = np.arange(n)
    cov[ids,ids] -= mic
    cov[ids,ids^1] += mic
    z = np.linalg.solve(K[np.ix_(tr,tr)]+penalty*cov,np.column_stack([target,np.ones(n)]))
    bias = z[:,:-1].sum(0)/z[:,-1].sum()
    return bias + K[np.ix_(te,tr)] @ (z[:,:-1]-z[:, -1:]*bias)
