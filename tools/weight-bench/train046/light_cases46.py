"""Frozen groups, channel controls and matched voiced frames. No cutoff search here."""
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from scipy.stats import spearmanr,rankdata
from scipy.optimize import linear_sum_assignment
from grid import ROOT,PRIOR,OUT,population
from matrix46 import load,DEST,categories
from light_audio46 import read,FIELDS
from confidence_noise import seed,PROFILES

SOURCES = ['corrected12','h12','h1rel','h1a3','tilt','low_high','interharmonic','hf_ratio',
           'periodicity','cpp','sharp']
FEATURES = ['ref','score','acoustic','harmonic','pitch','size','seconds','level_all','frames',
            'active','voiced','contact','breath','agreement','rated_pitch','rated_power','rated_dark',
            'spread','f1','f2','f3',*SOURCES]
MASKS = ['hit','miss','near','near_medium','false','very_light','hit_strict','miss_strict']
DIST = ['f0','f1','f2','f3','level']
CALIPER = np.array([1.5,120,250,350,4.0])


def masks(y,p):
    light = y<3.4
    near = (y>=3.4)&(y<4.)
    mid = (p>=3.4)&(p<4.6)
    return dict(hit=light&(p<3.4),miss=light&mid,near=near,near_medium=near&mid,
                false=(y>=3.4)&(y<4.6)&(p<3.4),very_light=y<2.8,
                hit_strict=light&(y>=2.8)&(p>=2.8)&(p<3.4),
                miss_strict=light&(y>=2.8)&mid)


def build():
    votes,scores = load()
    y = votes.mean(1)
    d = pd.read_csv(OUT/'vi.tsv',sep='\t')
    rating = lambda name:d[name].str.split('-',expand=True).astype(float).mean(1).to_numpy()
    meta = population('weight')
    contact = pd.read_csv(ROOT/'contactnet-rows.csv')
    libri = contact.corpus.eq('libri')
    assert not contact.loc[libri,'development'].any()
    assert np.array_equal(contact.loc[libri,'key'],meta.key.values.repeat(2))
    cq = np.load(ROOT/'contactnet.npz')['both-paired'][libri,0].reshape(-1,2)
    raw = np.mean([np.load(ROOT/f'certainty/{r}.npz')['values'][0,:,:2] for r in range(10)],0)
    np.testing.assert_allclose(raw[:,:,0],scores['0.4.6'],atol=.00005)
    assert np.allclose(raw[:,:,0],raw[:,:,1:3].mean(2))
    lower = ((votes.sum(1,keepdims=True)-votes)/3<3.4)
    base = dict(ref=y,agreement=(votes<=3).sum(1),stable_light=lower.all(1),spread=votes.std(1),
                stable=((lower==(y[:,None]<3.4)).all(1)),
                rated_pitch=rating('low-high'),rated_power=8-rating('powerful-weak'),
                rated_dark=8-rating('dark-bright'),rated_gender=8-rating('m-f'))
    with np.load(ROOT/'measured-scores.npz') as prev:
        prior = prev['prior'][:,:2]
    all_rows = []
    for mic in range(2):
        df = pd.DataFrame(base)
        df['path'] = mic
        df['number'] = np.arange(len(y))
        df['score'] = scores['0.4.6'][:,mic]
        df['baseline'] = scores['0.4.4'][:,mic]
        df['prior'] = prior[:,mic]
        df['acoustic'],df['harmonic'] = raw[:,mic,1],raw[:,mic,2]
        df['contact'] = cq[:,mic]
        for tag,use in masks(y,df.score.to_numpy()).items():
            df[tag] = use
        for i,key in enumerate(meta.key):
            r = read(i,mic)
            assert r['key'].item()==key
            stable = r['support']
            frames = pd.DataFrame(r['features'],columns=FIELDS).loc[stable]
            for k in ['seconds','voiced','level_all']:
                df.loc[i,k] = r[k].item()
            for k,v in frames.median().items():
                if k!='stable':
                    df.loc[i,k] = v
            df.loc[i,'frames'] = stable.sum()
            df.loc[i,'active'] = stable.mean()
            df.loc[i,'profile'] = PROFILES[seed(key)%4]
            with np.load(PRIOR/f'libri/{i}.npz') as prev:
                df.loc[i,'size'] = prev['dsp'][mic,1]
                df.loc[i,'pitch'] = 2**prev['pitch'][mic,0]
                df.loc[i,'breath'] = prev['dsp'][mic,3]
        all_rows.append(df)
    df = pd.concat(all_rows,ignore_index=True)
    df.to_csv(DEST/'readings.csv',index=False)
    return df


def summary(df):
    norm = df[df.path==0]
    rows = []
    for mic,g in df.groupby('path'):
        g = g.reset_index(drop=True)
        for tag in MASKS:
            # Use original groups for both paths, enabling within-take comparisons.
            subset = g[norm[tag].values]
            rows.append(dict(group=tag,mic=mic,n=len(subset),long=(subset.seconds>=10).sum(),
                    majority=(subset.agreement>=3).sum(),stable_light=subset.stable_light.sum(),
                    **subset[FEATURES].median().to_dict()))
    pd.DataFrame(rows).to_csv(DEST/'groups.csv',index=False)
    rng = np.random.default_rng(461007)
    result = []
    for key in ['hit','near','near_medium']:
        for metric in FEATURES:
            a = norm.loc[norm.miss,metric].dropna().to_numpy()
            b = norm.loc[norm[key],metric].dropna().to_numpy()
            sample = lambda x:np.median(rng.choice(x,(10000,len(x))),axis=1)
            lo,hi = np.quantile(sample(a)-sample(b),[.025,.975])
            rank = ((a[:,None]>b).mean()+.5*(a[:,None]==b).mean())
            result.append(dict(contrast='miss_minus_'+key,metric=metric,miss=np.median(a),
                    reference=np.median(b),delta=np.median(a)-np.median(b),lo=lo,hi=hi,rank=rank))
    pd.DataFrame(result).to_csv(DEST/'contrasts.csv',index=False)
    corr = []
    for key,sel in [('all',norm),('low_end',norm[norm.ref<4]),('light',norm[norm.ref<3.4])]:
        for metric in FEATURES[2:]+['rated_gender']:
            corr.append(dict(subset=key,metric=metric,n=len(sel),
                label=spearmanr(sel.ref,sel[metric],nan_policy='omit').statistic,
                model=spearmanr(sel.score,sel[metric],nan_policy='omit').statistic,
                residual=spearmanr(sel.score-sel.ref,sel[metric],nan_policy='omit').statistic))
    pd.DataFrame(corr).to_csv(DEST/'correlations.csv',index=False)
    print(pd.DataFrame(rows).query('mic==0').T.round(3).to_string())


def stable_frames(norm):
    blocks = []
    for i in norm.index[norm.ref<4]:
        r = read(i,0)
        block = pd.DataFrame(r['features'],columns=FIELDS)
        sel = r['support']&np.isfinite(block[DIST]).all(1)
        part = block[sel].copy()
        part['index'] = part.index
        part['speaker'] = i
        blocks.append(part)
    return pd.concat(blocks,ignore_index=True)


def frame_pairs(a,b):
    # Calipers operate in semitones, Hz for each resonance, and dB below own 95th percentile.
    # No spectrum, predictor or rating is used to minimize the distance.
    def key(v):
        x = v[DIST].to_numpy().copy()
        x[:,0] = 12*np.log2(x[:,0])
        return x/CALIPER
    u,v = key(a),key(b)
    score = cdist(u,v)
    score[cdist(u,v,'chebyshev')>1] = 1.e5
    i,j = linear_sum_assignment(score)
    valid = score[i,j]<1.e5
    return i[valid],j[valid],score[i[valid],j[valid]]


def match(df):
    norm = df[df.path==0]
    blocks = stable_frames(norm)
    select = lambda flag:blocks[blocks.speaker.isin(norm.index[norm[flag]])].reset_index(drop=True)
    rows = []
    for target in ['hit','near','near_medium']:
        a,b = select('miss'),select(target)
        ii,jj,gap = frame_pairs(a,b)
        assert not set(a.speaker)&set(b.speaker)
        x,y = a.iloc[ii].reset_index(drop=True),b.iloc[jj].reset_index(drop=True)
        data = pd.DataFrame(dict(speaker=x.speaker,ref_speaker=y.speaker,frame=x['index'],ref_frame=y['index'],distance=gap))
        # Equal weight to each missed speaker after the frame pairing.
        for k in DIST+SOURCES:
            data[k] = x[k]-y[k] if k!='f0' else 12*np.log2(x[k]/y[k])
            data['abs_'+k] = abs(data[k])
        data.to_csv(DEST/f'frames-miss-{target}.csv',index=False)
        med = data.groupby('speaker').median(numeric_only=True)
        for k in DIST+SOURCES:
            rows.append(dict(comparison=target,metric=k,n=len(data),miss_people=len(med),
                   other_people=data.ref_speaker.nunique(),delta=med[k].median(),positive=(med[k]>0).sum(),
                   median_gap=data['abs_'+k].median(),max_gap=data['abs_'+k].max()))
    pd.DataFrame(rows).to_csv(DEST/'matched.csv',index=False)


def main():
    df = build()
    summary(df)
    match(df)


if __name__=='__main__':
    main()
