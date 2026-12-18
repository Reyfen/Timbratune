"""Pair similar voiced frames under the existing calipers. Compare the same partners on mic 2."""
from functools import lru_cache
import numpy as np
import pandas as pd
from blind411 import ROOT,MODES
from light_audio46 import read,FIELDS
from light_cases46 import frame_pairs,DIST
from acoustic411 import SIGNS

CUES = ['h1rel','tilt','low_high','corrected12','h1a3','interharmonic']


@lru_cache(None)
def segments(i,path):
    record = read(i,path)
    a = pd.DataFrame(record['features'],columns=FIELDS)
    return a[record['support']&np.isfinite(a[DIST]).all(1)].reset_index(drop=True)


def run():
    pairs = pd.read_csv(ROOT/'partners.csv')
    rows,results = [],[]
    for p in pairs.itertuples():
        for path,mode in enumerate(MODES):
            a,b = segments(p.light,path),segments(p.medium,path)
            i,j,d = frame_pairs(a,b)
            x = a.iloc[i].reset_index(drop=True)
            y = b.iloc[j].reset_index(drop=True)
            delta = x-y
            delta['f0'] = 12*np.log2(x.f0/y.f0)
            rows.append(dict(source=p.mode,path=mode,light=p.light,medium=p.medium,chosen=p.chosen,
                             n=len(d),durable=p.robust,**{k:delta[k].median() for k in CUES},
                             **{k:abs(delta[k]).median() for k in DIST}))
    t = pd.DataFrame(rows)
    t.to_csv(ROOT/'frame-matches.csv',index=False)
    for (source,path),g in t.groupby(['source','path']):
        for k in [1,5,10]:
            u = g[g.n>=k]
            med = u.groupby('light')[CUES+DIST].median()
            for cue in CUES:
                v = med[cue].dropna()
                results.append(dict(source=source,path=path,minFrames=k,n=len(u),frames=u.n.sum(),
                                    people=len(v),metric=cue,median=v.median(),right=(v*SIGNS[cue]>0).sum(),
                                    **{d:med[d].median() for d in DIST}))
    pd.DataFrame(results).to_csv(ROOT/'frames.csv',index=False)
    # Compare one fixed set of score-matched original voices across both microphones,
    # regardless of whether the score still matches after changing the channel.
    original = pairs[pairs['mode']=='native']
    scores = pd.read_csv(ROOT.parent/'weight046/light-study/readings.csv')
    out = []
    for path,mode in enumerate(MODES):
        f = scores[scores.path==path].set_index('number')
        for k in CUES:
            gap = f.loc[original.light,k].values-f.loc[original.medium,k].values
            avg = pd.Series(.5+.5*np.sign(gap)*SIGNS[k],index=original.light).groupby(level=0).mean().mean()
            out.append(dict(path=mode,cue=k,right=(gap[original.chosen]*SIGNS[k]>0).sum(),allPairs=avg))
    pd.DataFrame(out).to_csv(ROOT/'same-voices.csv',index=False)
    print(pd.DataFrame(results).query('minFrames==5 and metric in ("tilt","h1rel")').round(3).to_string(index=False))


if __name__=='__main__':
    run()
