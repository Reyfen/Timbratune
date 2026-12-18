"""Dissect the saved 0.4.6 estimate and spectral slopes. Does the evidence extend above H1?"""
import numpy as np
import pandas as pd
from cohorts47 import read,S,group,GROUPS,EXTRA
from light_audio46 import read as old
from audio46 import center
from grid import ROOT


def branches():
    # Saved outer-speaker predictions, not the inner models or calibrated classification.
    z = np.stack([np.load(ROOT/f'certainty/{k}.npz')['values'][0,:,:2] for k in range(10)])
    rows,summary = [],[]
    for mic,g in read('readers').groupby('path'):
        g = g.reset_index(drop=True)
        a = z[:,:,mic]
        np.testing.assert_allclose(a[:,:,:3].mean(0),g[['score','acoustic','harmonic']],atol=5.e-5)
        for k,key in enumerate(['score','acoustic','harmonic']):
            scores = a[:,:,k]
            mean = scores.mean(0)
            r = pd.DataFrame(dict(path=mic,code=g.code,group=g.cohort,method=key,mean=mean,low=scores.min(0),
                              high=scores.max(0),spread=scores.std(0),light=(scores<3.4).sum(0),
                              gap=mean-g.ref,disagreement=a[:,:,3].mean(0),prior=a[:,:,6].mean(0)))
            rows.append(r)
            for tag in GROUPS+EXTRA:
                part = r[group(g,tag)]
                summary.append(dict(group=tag,method=key,path=mic,n=len(part),bias=part.gap.mean(),
                 mae=abs(part.gap).mean(),heavier=(part.gap>0).sum(),light=(part['mean']<3.4).sum(),
                 none=(part.light==0).sum(),always=(part.light==10).sum(),
                 fluctuates=((part.light>0)&(part.light<10)).sum(),sd=part.spread.median(),
                 typical_disagreement=part.disagreement.median()))
    pd.concat(rows,ignore_index=True).to_csv(S/'estimates.csv',index=False)
    out = pd.DataFrame(summary)
    out.to_csv(S/'branches.csv',index=False)
    print(out.query("group=='missed' or (group=='false_light' and path==0)").round(3).to_string(index=False))


def ladder(i,mic):
    oldspec = old(i,mic)
    data = {}
    for key in ['adjusted','raw']:
        h = oldspec[key]
        for lo,hi in [(1,12),(2,12),(3,12),(4,12),(1,4),(5,10)]:
            x = center(np.log2(np.arange(lo,hi+1)))
            data[f'{key}_{lo}_{hi}'] = h[:,lo-1:hi]@x/(x@x)
        data[key+'_h1'] = h[:,0]-h[:,1:].mean(1)
        data[key+'_h2'] = h[:,1]-h[:,2:].mean(1)
        data[key+'_body'] = h[:,2:5].mean(1)-h[:,7:12].mean(1)
    return pd.DataFrame(data).assign(keep=oldspec['support'])


def shape():
    d = read('readers')
    curves = []
    summaries = []
    for mic,g in d.groupby('path'):
        frames = {i:ladder(i,mic) for i in g.number}
        if mic==0:
            orig = frames
        med = pd.DataFrame([f[f.keep].drop(columns='keep').median() for f in frames.values()])
        np.testing.assert_allclose(med.adjusted_1_12,g.tilt,atol=.00005)
        for tag in GROUPS+EXTRA:
            for name,col in med[group(g,tag)].items():
                summaries.append(dict(group=tag,mic=mic,metric=name,median=col.median(),low=col.quantile(.25),
                                      high=col.quantile(.75),n=len(col)))
        curves.append(med.assign(code=g.code.values,mic=mic))
    pd.concat(curves,ignore_index=True).to_csv(S/'per-reader-ladder.csv',index=False)
    pd.DataFrame(summaries).to_csv(S/'ladder.csv',index=False)
    table = pd.concat(orig,names=['speaker','frame'])
    rows = []
    for file in sorted(S.glob('pairs-*.csv')):
        _,left,right = file.stem.split('-')
        p = pd.read_csv(file)
        def select(k,j):
            x = table.loc[pd.MultiIndex.from_frame(p[[k,j]])]
            assert x.keep.all()
            return x.drop(columns='keep').reset_index(drop=True)
        diff = select('speaker','frame')-select('other','other_frame')
        np.testing.assert_allclose(diff.adjusted_1_12,p.tilt,atol=.00005)
        for name,v in diff.groupby(p.speaker).median().items():
            rows.append(dict(left=left,right=right,metric=name,n=len(v),k=len(p),median=v.median(),
                           lower=(v<0).sum(),lo=v.quantile(.25),hi=v.quantile(.75)))
    pd.DataFrame(rows).to_csv(S/'matched-ladder.csv',index=False)


if __name__=='__main__':
    branches()
    shape()
