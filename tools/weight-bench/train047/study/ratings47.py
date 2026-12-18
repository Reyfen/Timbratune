"""Inspect individual votes and compare responses to pitch and estimated resonance size.
Unordered votes within a file. No rater is identified. No ratings are changed.
"""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.stats import spearmanr,rankdata
from cohorts47 import read,S,group,GROUPS,EXTRA
from matrix46 import load,ROOT,OUT

def votes(a):
    v,_ = load()
    assert np.array_equal(a.ref,v.mean(1))
    other = (v.sum(1,keepdims=True)-v)/3
    r = []
    for tag in GROUPS+['near_heavy']+EXTRA:
        use = group(a,tag)
        g = a[use]
        r.append(dict(group=tag,n=len(g),light=g.n_light.sum(),neutral=g.n_neutral.sum(),heavy=g.n_heavy.sum(),
                       three_light=(g.n_light>=3).sum(),split=(g.n_light==2).sum(),three_other=(g.n_light<=1).sum(),
                       unanimous_light=(g.n_light==4).sum(),overturn=g.drop_cross.sum(),outside=g.outside.sum(),
                       model_close=g.near_cut.sum(),median_span=(g.vote_max-g.vote_min).median(),
                       one_point_span=((g.vote_max-g.vote_min)<=1).sum(),
                       wide=((g.vote_max-g.vote_min)>=3).sum(),high_small=g.high_small.sum(),
                       remove_one_max=np.max(abs(other[use]-g.ref.values[:,None]),axis=1).mean(),
                       drop_outer=((other[use]<2.8).all(1)).sum()))
    result = pd.DataFrame(r)
    result.to_csv(S/'votes.csv',index=False)
    print(result.head(6).to_string(index=False))
    notes = []
    for i,x in enumerate(v.T):
        notes.append(dict(position=i+1,neutral=(x==4).sum(),n=len(x),sd=x.std(),below=(x<=3).sum(),
            light_if_dropped=(other[:,i]<3.4).sum(),extreme_if_dropped=(other[:,i]<2.8).sum(),
            across=((other[:,i]<3.4)!=(a.ref<3.4)).sum()))
    pd.DataFrame(notes).to_csv(S/'vote-positions.csv',index=False)
    # List same vote patterns. This controls the full vote distribution including disagreement.
    match = []
    for pattern,g in a.groupby('votes'):
        if len(g)<2 or g.ref.iloc[0]>4:
            continue
        match.append(dict(votes=pattern,n=len(g),min_score=g.score.min(),max_score=g.score.max(),
                  min_h=g.corrected12.min(),max_h=g.corrected12.max(),min_pitch=g.pitch.min(),
                  max_pitch=g.pitch.max(),size_span=np.ptp(g['size'].values),cases=' '.join(g.code)))
    pd.DataFrame(match).to_csv(S/'same-votes.csv',index=False)


def intervals(delta,i,j,n,seed):
    # Reweight each pair by the product of the resampling counts of its two readers.
    # This preserves shared readers and never forms a comparison with a duplicate of itself.
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(25):
        w = rng.multinomial(n,np.full(n,1/n),200)
        wt = w[:,i]*w[:,j]
        valid = wt.sum(1)>0
        values.append(wt[valid]@delta/wt[valid].sum(1,keepdims=True))
    return np.quantile(np.vstack(values),[.025,.975],axis=0)


def matched_readers(a):
    records,case_rows = [],[]
    # Form pairs using cues only, before looking at model or human scores.
    for scope,mask in [('full',np.ones(len(a),bool)),('light_end',a.ref<4),('central',abs(a.ref-4)<=1),
                       ('upper_pitch',a.pitch>=a.pitch.median()),('lower_pitch',a.pitch<a.pitch.median()),
                       ('smaller_size',a['size']<=a['size'].median()),('upper_small',a.high_small),
                       ('larger_size',a['size']>a['size'].median()),('strong_H1',a.corrected12>=a.corrected12.median())]:
        g = a[mask].reset_index(drop=True)
        for variant in ['standard','strict','alternate','no_tilt']:
            i,j = np.array(list(combinations(range(len(g)),2))).T
            limit = dict(corrected12=2.,h1rel=1.5,tilt=1.)
            if variant=='strict':
                limit = dict(corrected12=1.5,h1rel=1.,tilt=.75)
            if variant=='alternate':
                limit = dict(standard_corrected=2.,standard_rel=1.5,standard_tilt=1.)
            if variant=='no_tilt':
                limit = dict(corrected12=2.,h1rel=1.5)
            allowed = np.ones(len(i),bool)
            for key,cap in limit.items():
                x = g[key].values
                allowed &= abs(x[i]-x[j])<=cap
            i,j = i[allowed],j[allowed]
            f0 = 12*np.log2(g.pitch.values)
            size = g['size'].values
            p,s = f0[i]-f0[j],size[i]-size[j]
            # Orient all pairs to put the higher pitched and/or smaller reading first.
            for tag,eligible,first in [
                ('higher_smaller',(abs(p)>=2)&(abs(s)>=.04)&(s*p<0),p>0),
                ('pitch',(abs(p)>=2)&(abs(s)<.04),p>0),
                ('size',(abs(s)>=.04)&(abs(p)<1.5),s<0),
                ('higher_larger',(abs(p)>=2)&(abs(s)>=.04)&(s*p>0),p>0)]:
                u = np.where(first,i,j)[eligible]
                v = np.where(first,j,i)[eligible]
                if not len(u):
                    continue
                features = ['ref','score','error','n_light','rated_pitch','corrected12','h1rel','tilt','size']
                gap = g[features].values[u]-g[features].values[v]
                if scope=='full' and variant=='standard':
                    for r,idx in enumerate(u):
                        case_rows.append(dict(contrast=tag,first=g.code.iloc[idx],second=g.code.iloc[v[r]],
                                semitones=f0[idx]-f0[v[r]],**dict(zip(features,gap[r]))))
                lo,hi = intervals(gap,u,v,len(g),7197)
                for col,key in enumerate(features):
                    x = gap[:,col]
                    records.append(dict(population=scope,method=variant,contrast=tag,cue=key,n=len(g),
                         pairs=len(x),people=len(np.unique(np.r_[u,v])),
                         value=x.mean(),median=np.median(x),lo=lo[col],hi=hi[col],
                         lower=(x<0).sum(),equal=(x==0).sum(),higher=(x>0).sum(),
                         pitch_gap=np.median(f0[u]-f0[v]),size_gap=np.median(size[u]-size[v])))
    out = pd.DataFrame(records)
    out.to_csv(S/'matched-readers.csv',index=False)
    pd.DataFrame(case_rows).to_csv(S/'matched-reader-list.csv',index=False)
    print(out.query("method=='standard' and population=='full' and cue in ['ref','score','error']").round(3).to_string(index=False))


def size_sensitivity(df):
    rows = []
    for j,g in df.groupby('path'):
        g = g.copy()
        g['estimate23'] = -.5*np.log(g.f2*g.f3/(1500*2500))
        g['resonance3'] = -np.log(g.f3/2500)
        g['resonance2'] = -np.log(g.f2/1500)
        with np.load(S.parent/'base.npz') as raw:
            aux = raw['a'][np.arange(130)*34+j,:4]
        g['independent23'] = -.5*np.log(aux[:,2]*aux[:,3]/(1500*2500))
        for left,right in [('missed','detected'),('false_light','nearby'),('extreme','detected'),
                           ('missed','nearby'),('all_light','all_nearby')]:
            for key in ['size','estimate23','independent23','resonance3','resonance2','pitch','standard_f0','h1rel','corrected12']:
                x = g[key].values
                u,v = x[group(g,left)],x[group(g,right)]
                delta = u[:,None]-v
                ok = np.isfinite(delta)
                rows.append(dict(path=j,left=left,right=right,measure=key,n=ok.sum(),positive=(delta>0).sum(),
                         higher=(delta>0)[ok].mean(),low=np.nanmin(delta),median=np.nanmedian(delta),high=np.nanmax(delta)))
    pd.DataFrame(rows).to_csv(S/'size-robustness.csv',index=False)


def main():
    df = read('readers')
    a = df[df.path==0]
    votes(a)
    matched_readers(a)
    size_sensitivity(df)


if __name__=='__main__':
    main()
