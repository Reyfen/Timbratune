"""Can a source cue improve the complete decision, including false positives? Exploratory only."""
import numpy as np
import pandas as pd
from matrix46 import load,DEST,CUT
from light_bounds46 import nested,classify,stats,CURRENT

# Fixed ablations. The results are reported for every variant. No choice from the test rows.
SETS = dict(score=[],relative=['h1rel'],contrast=['corrected12'],both=['h1rel','corrected12'],
            context=['pitch','size'],joint=['h1rel','corrected12','pitch','size'])


def estimate(x,s,y,mask):
    train = mask.repeat(2)
    truth = y.repeat(2)[train]
    raw = s.ravel()
    weight = raw[train]
    result = {'base':raw[~train]}
    for design,fields in SETS.items():
        data = np.column_stack([raw]+[x[k] for k in fields])
        for local in [False,True]:
            # Fit a residual on all training speakers or emphasize readings on the light side.
            w = (np.clip((4.6-weight)/.9,0,1)**2 if local else np.ones_like(weight))
            u = data[train]
            mu = np.average(u,axis=0,weights=w)
            sd = np.sqrt(np.average((u-mu)**2,axis=0,weights=w)).clip(.001)
            z = ((data-mu)/sd).clip(-3,3)
            off = np.average(truth-weight,weights=w)
            # Each speaker contributes two channels. Shrink the correction towards zero.
            coef = np.linalg.solve((z[train].T*w)@z[train]+.25*w.sum()*np.eye(z.shape[1]),
                                    z[train].T@(w*(truth-weight-off)))
            test = raw[~train]
            gate = np.clip((4.6-test)/.9,0,1) if local else 1
            key = ('local_' if local else 'all_')+design
            result[key] = test+gate*(off+z[~train]@coef)
    return result


def run():
    full = pd.read_csv(DEST/'readings.csv').sort_values(['number','path'])
    y = load()[0].mean(1)
    ref = classify(y,CUT)
    long = full.seconds.values[::2]>=10
    x = {k:full[k].values for k in SETS['joint']}
    x['pitch'] = np.log2(x['pitch'])
    assert np.isfinite(np.array(list(x.values()))).all()
    np.testing.assert_array_equal(y.repeat(2),full.ref)
    out = {}
    for r in range(10):
        group,z = nested(r)
        for k in range(5):
            tr = group!=k
            pred = z[CURRENT][0].copy()
            pred[tr] = z[CURRENT][k+1,tr]
            for name,p in estimate(x,pred,y,tr).items():
                out.setdefault(name,np.full((10,130,2),np.nan))[r,~tr] = p.reshape(-1,2)
    np.testing.assert_allclose(out['base'].mean(0),load()[1][CURRENT],atol=.00005)
    rows = []
    rng = np.random.default_rng(83255)
    sample = rng.integers(0,130,size=(10000,130))
    li,mi = np.meshgrid(np.flatnonzero(y<3.4),np.flatnonzero((y>=3.4)&(y<4)),indexing='ij')
    opposed = 12*(x['pitch'][::2][li]-x['pitch'][::2][mi])<-1
    for j in range(2):
        for r in [*range(10),-1]:
            for name,v in out.items():
                score = (v.mean(0) if r<0 else v[r])[:,j]
                c = classify(score,CUT)
                assert np.isfinite(score).all()
                if name=='base':
                    orig = c
                    err = abs(score-y)
                rank = (score[li]<score[mi])+.5*(score[li]==score[mi])
                hit = (ref==c)
                gain = hit.astype(int)-(ref==orig).astype(int)
                lo,hi = np.quantile(gain[sample].sum(1),[.025,.975]) if r<0 else (np.nan,np.nan)
                a,b = np.quantile((abs(score-y)-err)[sample].mean(1),[.025,.975]) if r<0 else (np.nan,np.nan)
                rows.append(dict(method=name,path=j,rep=r,**stats(ref,c,np.ones(len(y),bool),long),
                                 gained=(gain>0).sum(),lost=(gain<0).sum(),lo=lo,hi=hi,
                                 mae=abs(score-y).mean(),mae_low=abs(score-y)[ref<2].mean(),
                                 mae_lower=a,mae_upper=b,rank=rank.mean(),opposed=rank[opposed].mean()))
    table = pd.DataFrame(rows)
    table.to_csv(DEST/'corrections.csv',index=False)
    print(table.query('rep==-1')[['method','path','exact','broad','light','false_light','reversed',
          'long_right','two_or_more','mae','mae_low','rank','opposed']].round(3).to_string(index=False))


if __name__=='__main__':
    run()
