"""Shared five-fold evaluation on four external corpora. Each person stays in one fold."""
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from common import OUT, ROOT as PREV, OLD, BANDS
from prepare45 import ROOT, TARGETS

BLOCKS = ['pitch','resonances','envelope','reduced','detail','noise','mel']
FOCUS = dict(weight=['reduced','detail','noise'], size=['resonances','mel','envelope'],
             impression=['pitch','resonances','mel','reduced'],
             breath=['detail','noise','reduced','mel'],contact=['reduced','detail','envelope'])


def load():
    m = pd.read_csv(ROOT/'manifest.csv')
    assert m.groupby('name').size().to_dict()==dict(libri=130,pvqd=296,vtr=516,ptdb=940)
    frames = []
    for row in m.itertuples():
        with np.load(ROOT/row.name/f'{row.i}.npz') as raw:
            assert raw['rec'].item()==row.key
            frames.append({k:raw[k] for k in raw.files if k!='rec'})
    x = {k:np.vstack([v[k] for v in frames]) for k in frames[0]}
    assert all(v.shape[0]==2*len(m) and np.isfinite(v).all() for v in x.values())
    y = m[TARGETS].to_numpy().repeat(2,axis=0)
    rng = np.random.default_rng(43300)
    with np.load(OUT/'kit-build/WeightLab/data/corpus.npz') as data:
        folds = data['fold'][264:524:2]
        assert np.allclose(data['y'][264:524],(y[:260,0]-1)/6)
    parts = np.zeros((10,len(m)),dtype=int)
    parts[0,:130] = folds
    for r in range(1,10):
        parts[r,:130] = rng.permutation(np.arange(130)%5)
    for name in ['ptdb','vtr','pvqd']:
        ix = np.where(m.name==name)[0]
        codes = pd.factorize(m.speaker.iloc[ix])[0]
        for r in range(10):
            parts[r,ix] = rng.permutation(np.arange(codes.max()+1)%5)[codes]
    for fold in parts:
        assert pd.Series(fold).groupby(m.speaker).nunique().max()==1
    return m,x,y,parts.repeat(2,axis=1)


def inputs(x,keys):
    return np.column_stack([x[k] for k in keys])


def record(y,p,m,name):
    rows = []
    for j,key in enumerate(TARGETS):
        for mic in range(2):
            valid = np.flatnonzero(np.isfinite(y[:,j]) & (np.arange(len(y))%2==mic))
            a,b = y[valid,j],p[valid,j]
            assert np.isfinite(b).all()
            row = dict(method=name,target=key,mic=mic,n=len(a),mae=abs(a-b).mean(),
                       rho=spearmanr(a,b).statistic)
            if key=='weight':
                actual,pred = [np.digitize((v-1)/6,BANDS) for v in (a,b)]
                row.update(correct=(pred==actual).sum(),light=(pred[actual==0]==0).sum(),
                           false_light=(pred[actual!=0]==0).sum(),opposite=(abs(actual-pred)==2).sum(),
                           heavy=(pred[actual==2]==2).sum(),over_one=(abs(a-b)>1).sum())
            if key=='contact':
                speaker = m.speaker.to_numpy()[valid//2]
                row['within'] = np.median([spearmanr(a[speaker==s],b[speaker==s]).statistic
                                           for s in np.unique(speaker)])
            rows.append(row)
    return rows


def summary(y,m,methods,file):
    df = pd.DataFrame([r for key,p in methods.items() for r in record(y,p,m,key)])
    df.to_csv(ROOT/(file+'.csv'),index=False,float_format='%.6f')
    print(df[df.mic==0].pivot(index='target',columns='method',values='rho').round(3).to_string())
    print(df[df.target=='weight'][['method','mic','correct','light','false_light','opposite','mae']].round(3).to_string(index=False))
    np.savez(ROOT/(file+'.npz'),**methods)


def rules(x):
    # Fixed, non-learned comparisons. Larger values mean a thicker sound,
    # lower resonances, more masculine impression, more air noise or greater contact.
    z = x['dsp'].copy()
    # Use a fixed F0 and resonance combination as an impression comparator.
    return z


def calibrate(v,y):
    # Reporting the raw rank correlation separately avoids calling the
    # train-only linear unit conversion a pure hand-coded predictor.
    coeff = max(0.,np.cov(v,y,ddof=0)[0,1]/(v.var()+1.e-10))
    return y.mean()-coeff*v.mean(),coeff


def ridge(x,y,train,test,amount):
    z = ((x-x[train].mean(0))/x[train].std(0).clip(1.e-4)).clip(-4,4)
    a = z[train]
    coef = np.linalg.solve(a.T@a+np.eye(a.shape[1])*len(train)*amount,a.T@(y[train]-y[train].mean()))
    return y[train].mean()+z[test]@coef


def baseline():
    m,x,y,groups = load()
    dsp = rules(x)
    raw = []
    for j,key in enumerate(TARGETS):
        for mic in range(2):
            use = np.isfinite(y[:,j]) & (np.arange(len(y))%2==mic)
            raw.append(dict(target=key,mic=mic,rho=spearmanr(dsp[use,j],y[use,j]).statistic))
    pd.DataFrame(raw).to_csv(ROOT/'rules.csv',index=False)
    print(pd.DataFrame(raw))
    out = {k:np.zeros_like(y) for k in ['converted','linear','linear_focus']}
    # Simultaneously predict the unlabeled targets on other datasets, with
    # no test-person recordings eligible for fitting or standardization.
    for j,key in enumerate(TARGETS):
        focused = inputs(x,FOCUS[key])
        full = inputs(x,BLOCKS)
        for group in groups:
            for k in range(5):
                train = np.flatnonzero(np.isfinite(y[:,j]) & (group!=k))
                te = np.flatnonzero(group==k)
                a,b = calibrate(dsp[train,j],y[train,j])
                out['converted'][te,j] += (a+b*dsp[te,j])/len(groups)
                out['linear'][te,j] += ridge(full,y[:,j],train,te,1.)/len(groups)
                out['linear_focus'][te,j] += ridge(focused,y[:,j],train,te,1.)/len(groups)
    summary(y,m,out,'baselines')


if __name__=='__main__':
    baseline()
