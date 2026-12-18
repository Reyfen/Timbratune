"""A separate binary light detector. Report tradeoffs before using any score for advice."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import roc_auc_score
from matrix46 import load,DEST,CUT,ROOT
from light_bounds46 import nested,classify,stats,CURRENT
from light_cues46 import SETS


def run():
    full = pd.read_csv(DEST/'readings.csv').sort_values(['number','path'])
    votes,scores = load()
    y,p = votes.mean(1),scores[CURRENT]
    ref = classify(y,CUT)
    long = full.seconds.values[::2]>=10
    x = {k:full[k].values for k in SETS['joint']}
    x['pitch'] = np.log2(x['pitch'])
    np.testing.assert_array_equal(y.repeat(2),full.ref)
    out = {}
    designs = dict(SETS,source=['h1rel','corrected12'])
    for r in range(10):
        group,z = nested(r)
        for k in range(5):
            tr = group!=k
            pred = z[CURRENT][0].copy()
            pred[tr] = z[CURRENT][k+1,tr]
            train = tr.repeat(2)
            for name,fields in designs.items():
                vectors = [x[f] for f in fields]
                if name!='source':
                    vectors.append(pred.ravel())
                data = np.column_stack(vectors)
                pipe = make_pipeline(StandardScaler(),LogisticRegression(C=.25,max_iter=400))
                pipe.fit(data[train],(y[tr]<3.4).repeat(2))
                prob = pipe.predict_proba(data[~train])[:,1].reshape(-1,2)
                out.setdefault(name,np.full((10,130,2),np.nan))[r,~tr] = prob
    probs = {key:z.mean(0) for key,z in out.items()}
    with np.load(ROOT/'certainty.npz') as prev:
        probs['previous'] = prev['separate'][:,:2,0]
    rows,bins = [],[]
    for j in range(2):
        light = ref<2
        base = classify(p[:,j],CUT)
        miss = light&(base==2)
        for name,est in probs.items():
            a = est[:,j]
            brier = ((a-light)**2).mean()
            auc = roc_auc_score(light,a)
            for t in [.5,1/3]:
                for mode in ['replace','add']:
                    pred = base.copy()
                    if mode=='replace':
                        pred[(base<2)&(a<t)] = 2
                    pred[(base==2)&(a>=t)] = 1
                    rows.append(dict(method=name,path=j,mode=mode,threshold=t,brier=brier,auc=auc,
                              new_light=(miss&(a>=t)).sum(),new_false=((~light)&(base==2)&(a>=t)).sum(),
                              **stats(ref,pred,np.ones(len(y),bool),long)))
            for low,high in zip([0,.1,.25,.5,.75],[.1,.25,.5,.75,1.01]):
                sel = (a>=low)&(a<high)
                if sel.any():
                    bins.append(dict(method=name,path=j,low=low,n=sel.sum(),average=a[sel].mean(),
                                observed=light[sel].mean(),light=light[sel].sum(),missed=miss[sel].sum()))
    result = pd.DataFrame(rows)
    result.to_csv(DEST/'light-detector.csv',index=False)
    pd.DataFrame(bins).to_csv(DEST/'light-bins.csv',index=False)
    print(result.query("mode=='add'")[['method','threshold','path','brier','auc','broad','light','false_light','long_right']].round(3).to_string(index=False))


if __name__=='__main__':
    run()
