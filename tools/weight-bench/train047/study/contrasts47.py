"""Reader-first comparisons and acoustic matches. Preserve original cohorts on the changed channel."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu
from cohorts47 import read,S,group,previous,PRIMARY,GROUPS,CUES
from light_cases46 import frame_pairs,CALIPER,DIST

PAIRS = [('missed','detected'),('missed','nearby'),('false_light','nearby'),('false_light','detected'),
         ('extreme','detected'),('extreme','nearby'),('missed','false_light'),('extreme','missed'),
         ('extreme','false_light'),('detected','nearby'),('missed','all_nearby'),
         ('all_light','all_nearby'),('all_light','all_medium')]
PROBES = ['score','baseline','ref','error','acoustic','harmonic','rated_pitch','rated_power','rated_dark',
          'clear','firm','spread','seconds','peak2','levelContrast','agree_f0','iqr12','iqrRel','core_corrected',
          'standard_corrected','periodic_corrected','core_rel','standard_rel','periodic_rel','verified12','verifiedRel',
          'earlier_12','later_12']
METRICS = ['corrected12','h1rel','h12','tilt','hf_ratio','lp12','lp20','peak2','periodicity',
           'h1raw','comb','h1_4','h1_10','dcrest','asym','h2_4','rough','low_high','interharmonic']


def group_tests(df):
    rng = np.random.default_rng(411652)
    records = []
    for mic,g in df.groupby('path'):
        for left,right in PAIRS:
            a = g[group(g,left)]
            b = g[group(g,right)]
            assert set(a.number).isdisjoint(b.number)
            for key in CUES+PROBES:
                u,v = a[key].dropna().to_numpy(),b[key].dropna().to_numpy()
                if min(len(u),len(v))<2:
                    continue
                gap = np.median(u)-np.median(v)
                # Full means and individual medians have no frame weighting.
                pick = lambda w:np.median(rng.choice(w,(5000,len(w))),axis=1)
                lo,hi = np.quantile(pick(u)-pick(v),[.025,.975])
                loo = list(np.median(np.delete(u,i))-np.median(v) for i in range(len(u)))
                loo += [np.median(u)-np.median(np.delete(v,i)) for i in range(len(v))]
                w = u[:,None]-v
                rank = (w>0).mean()+.5*(w==0).mean()
                p = np.nan
                if key in PRIMARY:
                    # Only continuous pre-specified variables enter the exact rank tests.
                    assert len(np.unique(np.r_[u,v]))==len(u)+len(v)
                    p = mannwhitneyu(u,v,method='exact').pvalue
                records.append(dict(path=mic,left=left,right=right,metric=key,n=len(u),m=len(v),
                             left_mid=np.median(u),right_mid=np.median(v),delta=gap,lo=lo,hi=hi,
                             rank=rank,loo_min=min(loo),loo_max=max(loo),p=p))
    out = pd.DataFrame(records)
    use = out.path.eq(0)&out.p.notna()&out.set_index(['left','right']).index.isin(PAIRS[:6])
    ids = out[use].sort_values('p').index
    assert len(ids)==36
    out.loc[ids,'holm'] = np.minimum(1,np.maximum.accumulate(out.loc[ids,'p'].values*np.arange(len(ids),0,-1)))
    out.to_csv(S/'contrasts.csv',index=False)
    print(out.loc[ids[:6],['left','right','metric','delta','lo','hi','rank','p','holm']].round(5).to_string(index=False))


def frame_data(x):
    rows = []
    for i in x.number:
        d = previous(i,0)
        d['speaker'] = i
        d['frame'] = d.index
        d['peak2'] = abs(d.f1-2*d.f0)
        rows.append(d[d.use&np.isfinite(d[DIST]).all(axis=1)])
    return pd.concat(rows,ignore_index=True)


def matched(a):
    rows,individual = [],[]
    frames = frame_data(a)
    for key in ['default','avoid_H2','near_H2','louder','quieter','central']:
        keep = {'default':frames.use,'avoid_H2':frames.peak2>=100,'near_H2':frames.peak2<100,
                'louder':frames.level>=-6,'quieter':frames.level< -6,
                'central':(abs(frames.jump)<4)&(frames.periodicity>.85)&(frames.f0_motion<.8)}[key]
        d = frames[keep]
        def members(tag):
            return d[d.speaker.isin(a.number[group(a,tag)])].reset_index(drop=True)
        for left,right in PAIRS:
            if key!='default' and (left,right) not in PAIRS[:6]:
                continue
            u,v = members(left),members(right)
            if not len(u) or not len(v):
                continue
            i,j,distance = frame_pairs(u,v)
            l,r = (g.iloc[k].reset_index(drop=True) for g,k in [(u,i),(v,j)])
            assert not l.duplicated(['speaker','frame']).any()
            assert not r.duplicated(['speaker','frame']).any()
            assert not set(l.speaker)&set(r.speaker)
            if not len(l):
                continue
            cols = DIST+METRICS
            diff = l[cols]-r[cols]
            diff['f0'] = 12*np.log2(l.f0/r.f0)
            assert np.all(abs(diff[DIST])<=CALIPER+1.e-6)
            per = diff.groupby(l.speaker).median()
            other = diff.groupby(r.speaker).median()
            if key=='default':
                combined = pd.DataFrame(dict(speaker=l.speaker,frame=l.frame,other=r.speaker,other_frame=r.frame,
                      cost=distance,start=l.time,second=r.time))
                combined.join(diff).to_csv(S/f'pairs-{left}-{right}.csv',index=False)
                for who,g in combined.groupby('speaker'):
                    record = dict(left=left,right=right,number=who,n=len(g),other_n=g.other.nunique())
                    record.update(per.loc[who].to_dict())
                    individual.append(record)
            for metric in cols:
                rows.append(dict(left=left,right=right,subset=key,metric=metric,
                      pairs=len(diff),n=len(per),m=len(other),delta=per[metric].median(),
                      positive=(per[metric]>0).sum(),other_delta=other[metric].median(),
                      q25=per[metric].quantile(.25),q75=per[metric].quantile(.75),
                      median_abs=abs(diff[metric]).median(),max_abs=abs(diff[metric]).max()))
    out = pd.DataFrame(rows)
    out.to_csv(S/'matching.csv',index=False)
    pd.DataFrame(individual).to_csv(S/'individual-matches.csv',index=False)
    print(out.query("metric=='corrected12' and subset=='default'").round(2).to_string(index=False))


def main():
    df = read('readers')
    group_tests(df)
    matched(df[df.path==0])


if __name__=='__main__':
    main()
