"""Lock the five comparison groups to original 0.4.6 readings and verify all record keys."""
from itertools import product
import numpy as np
import pandas as pd
from matrix46 import load,DEST,OUT,ROOT,population
from source47 import CACHE,FIELDS as DETAIL
from dense47 import DENSE,FEATURES,S
from light_audio46 import read as earlier,FIELDS
from light_intervene46 import TRIALS

GROUPS = ['detected','missed','nearby','false_light','extreme']
LABELS = ['Light → light','Light → medium','Nearby medium → medium','Medium → light','Overly light']
EXTRA = ['all_nearby','all_light','all_medium','all_heavy','posture','all']
CUES = ['corrected12','h1rel','h12','tilt','hf_ratio','comb','periodicity','dcrest','lp12','lp20',
        'h1raw','rough','crest','asym','h1_4','h1_10','cpp','contact','breath','pitch','size']
PRIMARY = ['corrected12','h1rel','tilt','hf_ratio','pitch','size']


def read(table):
    return pd.read_csv(S/(table+'.csv'))


def group(frame,tag):
    if tag=='all':
        return np.ones(len(frame),bool)
    if tag=='all_nearby':
        return (frame.ref.values>=3.4)&(frame.ref.values<4)
    if tag=='all_light':
        return frame.ref.values<3.4
    if tag=='all_medium':
        return (frame.ref.values>=3.4)&(frame.ref.values<4.6)
    if tag=='all_heavy':
        return frame.ref.values>=4.6
    if tag=='posture':
        return frame.high_small.values
    return frame.cohort.values==tag


def dense(i,j=0):
    with np.load(DENSE/f'{i}.npz') as raw:
        frame = pd.DataFrame(raw['data'+str(j)],columns=FEATURES)
        for k in ['core','standard','periodic','burst']:
            frame[k] = frame[k].astype(bool)
        return frame


def previous(i,j=0):
    r = earlier(i,j)
    data = pd.DataFrame(r['features'],columns=FIELDS)
    with np.load(CACHE/f'{i}.npz') as f:
        extra = pd.DataFrame(f['frames'+str(j)],columns=DETAIL)
        np.testing.assert_allclose(extra.lp16,data.corrected12,atol=.00005)
    return data.join(extra[[k for k in DETAIL if k not in data]]).assign(use=r['support'])


def groups(df):
    v,p = df.ref.values,df.score.values
    label = np.full(len(df),'rest',object)
    for k,m in zip(GROUPS,[df.hit_strict,df.miss_strict,df.near_medium,df['false'],df.very_light]):
        assert np.all(label[m]=='rest')
        label[m] = k
    label[df.near&(label=='rest')] = 'near_heavy'
    assert [(label==k).sum() for k in GROUPS]==[5,8,25,3,5]
    assert np.array_equal((v<3.4)&(p>=3.4)&(v>=2.8),label=='missed')
    assert np.array_equal((v<4)&(v>=3.4)&(p>=3.4)&(p<4.6),label=='nearby')
    return label


def measure(i,mic):
    old = previous(i,mic)
    frame = old[old.use]
    new = dense(i,mic)
    out = {'bursts':int(new.burst.sum()),'periodic_sec':new.periodic.sum()*.01}
    for key in DETAIL:
        out[key] = frame[key].median()
    for tag in ['periodic','standard','core']:
        d = new[new[tag]]
        out[tag+'_n'] = len(d)
        for name in ['h12','rel','corrected','high','tilt','f0','comb']:
            out[tag+'_'+name] = d[name].median()
    # Independent pitch at the nearest 10ms grid point. Reject weak periodicity.
    index = np.rint((frame.time.values-.03)*100).astype(int).clip(0,len(new)-1)
    g = new.iloc[index]
    match = (abs(12*np.log2(g.f0.values/frame.f0.values))<=.75)&(g.cmnd.values<.23)
    out['agree_f0'] = match.mean()
    without = frame[match]
    out['verified12'] = without.corrected12.median()
    out['verifiedRel'] = without.h1rel.median()
    out['iqr12'] = frame.corrected12.quantile(.75)-frame.corrected12.quantile(.25)
    out['iqrRel'] = frame.h1rel.quantile(.75)-frame.h1rel.quantile(.25)
    out['peak2'] = (abs(frame.f1-2*frame.f0)<100)[frame.f1.notna()].mean()
    out['levelContrast'] = frame[frame.level>=frame.level.median()].corrected12.median()-frame[frame.level<frame.level.median()].corrected12.median()
    for interval,keep in [('earlier',new.time<new.time.max()/2),('later',new.time>=new.time.max()/2)]:
        d = new[new.standard&keep]
        out[interval+'_n'] = len(d)
        out[interval+'_12'] = d.corrected.median()
        out[interval+'_rel'] = d.rel.median()
    return out


def identify():
    v,models = load()
    df = pd.read_csv(DEST/'readings.csv')
    keys = population('weight').key.values
    all_votes = pd.read_csv(OUT/'vi.tsv',sep='\t')
    assert all(x.endswith('/'+k+'.wav') for x,k in zip(all_votes.wav_path,keys))
    assert df.number.tolist()==list(range(130))*2
    raw = df[df.path==0]
    labels = groups(raw)
    np.testing.assert_allclose(raw.ref,v.mean(1))
    other = (v.sum(1,keepdims=True)-v)/3
    draws = v[:,np.array(list(product(range(4),repeat=4)))].mean(2)
    full = []
    intervened = np.load(DEST/'trial-scores.npz')['hard'][:,15:]
    stress = np.load(ROOT/'unseen-scores.npz')['hard']
    for j in [0,1]:
        a = df[df.path==j].copy().reset_index(drop=True)
        a['cohort'] = labels
        a['code'] = [f'R{i+1:03d}' for i in a.number]
        np.testing.assert_allclose(a.score,models['0.4.6'][:,j])
        a['legacy'] = models['0.3.2'][:,j]
        a['high_small'] = (raw.pitch>=raw.pitch.median())&(raw['size']<=raw['size'].median())
        a['votes'] = [' '.join(map(str,sorted(line.astype(int)))) for line in v]
        a['n_light'] = (v<=3).sum(1)
        a['n_neutral'] = (v==4).sum(1)
        a['n_heavy'] = (v>=5).sum(1)
        a['drop_min'] = other.min(1)
        a['drop_max'] = other.max(1)
        a['vote_min'] = v.min(1)
        a['vote_max'] = v.max(1)
        a['rate_vote'] = (draws<3.4).mean(1)
        a['drop_cross'] = (other.min(1)<3.4)&(other.max(1)>=3.4)
        a['outside'] = (a.score>v.max(1))|(a.score<v.min(1))
        a['near_cut'] = abs(a.score-3.4)<.125
        a['error'] = a.score-a.ref
        for key in ['clear-hoarse','firm-relaxed','powerful-weak','youthful-aged','dark-bright','calm-restless']:
            a[key.split('-')[0]] = 8-all_votes[key].str.split('-',expand=True).astype(float).mean(1)
        more = pd.DataFrame([measure(i,j) for i in range(len(a))])
        a = a.join(more[[k for k in more if k not in a]])
        if j==0:
            for k,name in enumerate(TRIALS):
                a['probe_'+name] = intervened[:,k]
            for k,key in enumerate(['close','pops','clipping','headset','room','auto_gain'],4):
                a['probe_'+key] = stress[:,k]
            a['light_rooms'] = (stress[:,15:25]<3.4).sum(1)
            a['pitch_swing'] = a.probe_pitch_down-a.probe_pitch_up
            a['h1_swing'] = a.probe_h1_down-a.probe_h1_up
            a['tract_swing'] = a.probe_tract_down-a.probe_tract_up
            a['room_median'] = np.median(stress[:,15:25],axis=1)
        full.append(a)
    out = pd.concat(full,ignore_index=True)
    out.to_csv(S/'readers.csv',index=False)
    return out


def summarize(d):
    summary = []
    for j in [0,1]:
        a = d[d.path==j]
        for tag in GROUPS+['near_heavy']+EXTRA:
            g = a[group(a,tag)]
            cols = g.select_dtypes(include='number')
            med = cols.median()
            p25,p75 = cols.quantile(.25),cols.quantile(.75)
            for key in cols:
                summary.append(dict(group=tag,mic=j,metric=key,n=cols[key].count(),median=med[key],mean=cols[key].mean(),
                                   q25=p25[key],q75=p75[key],minimum=cols[key].min(),maximum=cols[key].max()))
    pd.DataFrame(summary).to_csv(S/'distribution.csv',index=False)
    r = d[d.path==0]
    print(r.groupby('cohort')[['ref','score','pitch','size','corrected12','lp12','lp20','standard_corrected','core_corrected',
          'h1rel','h12','tilt','hf_ratio','contact','pitch_swing','tract_swing','h1_swing']].median().round(2).to_string())


if __name__=='__main__':
    summarize(identify())
