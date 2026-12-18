"""Inspect vote robustness, matched spectra and transfer before learning any range boundaries."""
import numpy as np
import pandas as pd
import soundfile as sf
from scipy.stats import spearmanr
from scipy.spatial.distance import cdist
from matrix46 import load,DEST,OUT,ROOT
from light_audio46 import read,measure,FS,FIELDS
from light_cases46 import SOURCES
from teachers_fetch import DIR
from teachers import STEPS,CHANGES
from acoustic import resample
from confidence_noise import degrade


def ratings(df):
    v,s = load()
    y = v.mean(1)
    # Vote positions are anonymous. No assumption of identity across different files.
    other = (v.sum(1,keepdims=True)-v)/3
    rows = []
    for key in ['hit','miss','near','near_medium','very_light','hit_strict','miss_strict','false']:
        use = df[key].values
        g = v[use]
        z = s['0.4.6'][use,0]
        rows.append(dict(group=key,n=use.sum(),under3_4=(g<=3).sum(),neutral=(g==4).sum(),heavy=(g>4).sum(),
                    majority=((g<=3).sum(1)>=3).sum(),unanimous=((g<=3).sum(1)==4).sum(),
                    stable_light=(other[use]<3.4).all(1).sum(),
                    drop_one=((other[use]<3.4).any(1)&(other[use]>=3.4).any(1)).sum(),
                    within_votes=((z>=g.min(1))&(z<=g.max(1))).sum(),
                    model_above_all=(z>g.max(1)).sum(),
                    model_mae=abs(z-g.mean(1)).mean(),vote_mae=abs(g-other[use]).mean()))
    pd.DataFrame(rows).to_csv(DEST/'listener-review.csv',index=False)
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    aux = []
    for group,use in [('all',np.ones(130,bool)),('low',y<4)]:
        for cue in ['pitch','size','rated_pitch','rated_gender','corrected12','h1rel','hf_ratio','contact']:
            x = df[cue].values
            corr = lambda a,b:spearmanr(a[use],b[use]).statistic
            rng = np.random.default_rng(74460)
            ix = rng.choice(np.flatnonzero(use),(5000,use.sum()))
            from scipy.stats import rankdata
            def boot(a,b):
                u,w = (rankdata(t[ix],axis=1) for t in (a,b))
                u -= u.mean(1,keepdims=True)
                w -= w.mean(1,keepdims=True)
                return (u*w).sum(1)/np.sqrt((u*u).sum(1)*(w*w).sum(1))
            pred = df.score.values
            lo,hi = np.quantile(boot(x,pred)-boot(x,y),[.025,.975])
            aux.append(dict(group=group,cue=cue,model=corr(x,pred),human=corr(x,y),
                            difference=corr(x,pred)-corr(x,y),lo=lo,hi=hi))
    pd.DataFrame(aux).to_csv(DEST/'cue-associations.csv',index=False)


def spectra(df):
    rows = []
    people = {}
    conditions = ['hit','miss','near','near_medium','false','very_light','hit_strict','miss_strict']
    for j in range(2):
        data = [read(i,j) for i in range(130)]
        for field in ['raw','adjusted','spectrum']:
            def profile(r):
                row = r[field][r['support']]
                if field!='spectrum':
                    row = row-row[:,:1]
                return np.median(row,0)
            x = np.stack([profile(r) for r in data])
            if field=='spectrum':
                # 80 consecutive 62.5 Hz bands below 5 kHz. Average in the power domain.
                x = 10*np.log10((10**(x[:,:640].reshape(len(x),80,8)/10)).mean(2))
            people[(field,j)] = x
            for key in conditions:
                v = x[df[key].values]
                q = np.quantile(v,[.25,.5,.75],axis=0)
                for k in range(len(q[0])):
                    rows.append(dict(path=j,metric=field,group=key,bin=k+1,low=q[0,k],median=q[1,k],high=q[2,k]))
    pd.DataFrame(rows).to_csv(DEST/'profiles.csv',index=False)
    return people


def rank_tests(df,people,full):
    # Diagnostic discrimination inside the light end only. Remove BOTH speakers for
    # every comparison, including the other microphone copy, before fitting.
    eligible = df.ref.values<4
    left = np.flatnonzero(df.ref.values<3.4)
    right = np.flatnonzero(df.near.values)
    contrasts = np.array([(a,b) for a in left for b in right])
    results = []
    fixed = {'pitch':('pitch',1),'size':('size',-1),'corrected12':('corrected12',1),
             'h1rel':('h1rel',1),'h12':('h12',1),'tilt':('tilt',-1),'contact':('contact',-1),
             'stored_model':('score',-1)}
    for j in range(2):
        d = full[full.path==j].reset_index(drop=True)
        a,b = contrasts.T
        predictions = {name:(d[k].values[a]-d[k].values[b])*direction for name,(k,direction) in fixed.items()}
        for name,x in [('spectrum',people['spectrum',j]),('harmonics',people['raw',j]),
                       ('reduced',people['adjusted',j]),('acoustics',d[SOURCES].values),
                       ('pitch_size',d[['pitch','size']].values)]:
            if name in ['reduced','harmonics']:
                x = x[:,1:]
            assert np.isfinite(x[eligible]).all()
            vals = []
            for i,k in contrasts:
                sel = eligible.copy()
                sel[[i,k]] = False
                z = ((x-x[sel].mean(0))/x[sel].std(0).clip(.001)).clip(-4,4)
                y = (df.ref.values[sel]<3.4).astype(float)
                u = z[sel]
                w = np.linalg.solve(u.T@u+len(y)*np.eye(z.shape[1]),u.T@(y-y.mean()))
                vals.append((z[i]-z[k])@w)
            predictions['pair_held_'+name] = np.asarray(vals)
        for name,delta in predictions.items():
            for kind,use in [('all',np.ones(len(a),bool)),('miss',df.miss.values[a])]:
                hit = (delta>0)+.5*(delta==0)
                p = hit[use].reshape(-1,len(right))
                rng = np.random.default_rng(7451)
                u = rng.multinomial(len(p),np.full(len(p),1/len(p)),5000)
                v = rng.multinomial(len(right),np.full(len(right),1/len(right)),5000)
                lo,hi = np.quantile(((u@p)*v).sum(1)/p.size,[.025,.975])
                results.append(dict(path=j,subset=kind,method=name,n=p.size,correct=hit[use].sum(),rate=hit[use].mean(),lo=lo,hi=hi))
    out = pd.DataFrame(results)
    out.to_csv(DEST/'light-near-ranks.csv',index=False)
    print(out.query("path==0 and subset=='all'").round(3).to_string(index=False))


def opposed(df,full):
    """Keep the original pitch and size strata fixed when the channel changes."""
    i,j = np.meshgrid(np.flatnonzero(df.ref<3.4),np.flatnonzero(df.near),indexing='ij')
    gap = lambda x:x[i]-x[j]
    pitch = gap(12*np.log2(df.pitch.values))
    size = gap(df['size'].values)
    stable = df.stable_light.values[i]&df.stable.values[j]
    parts = dict(all=np.ones_like(i,bool),lower=pitch<-1,similar=abs(pitch)<=1,higher=pitch>1,
                 lower_larger=(pitch<-1)&(size>0),higher_smaller=(pitch>1)&(size<0),
                 stable=stable,strict=df.ref.values[i]>=2.8)
    rng = np.random.default_rng(461118)
    u = rng.multinomial(len(i),np.full(len(i),1/len(i)),5000)
    v = rng.multinomial(i.shape[1],np.full(i.shape[1],1/i.shape[1]),5000)
    results = []
    for path,g in full.groupby('path'):
        def rank(k,direction):
            delta = direction*gap(g[k].values)
            return (delta>0)+.5*(delta==0)
        base = rank('score',-1)
        for key,direction in dict(score=-1,baseline=-1,acoustic=-1,harmonic=-1,h1rel=1,
                                  h12=1,corrected12=1,contact=-1,hf_ratio=-1,tilt=-1).items():
            rate = rank(key,direction)
            for label,mask in parts.items():
                # Resample both sides of the comparison. Pairs share speakers.
                denom = ((u@mask)*v).sum(1)
                num = ((u@((rate-base)*mask))*v).sum(1)
                lo,hi = np.quantile(num[denom>0]/denom[denom>0],[.025,.975])
                results.append(dict(path=path,subset=label,method=key,n=mask.sum(),
                                 left=mask.any(1).sum(),right=mask.any(0).sum(),
                                 correct=rate[mask].sum(),rate=rate[mask].mean(),
                                 delta=(rate-base)[mask].mean(),lo=lo,hi=hi))
    pd.DataFrame(results).to_csv(DEST/'against-pitch.csv',index=False)


def transfer():
    # Direction of intended increases on the public Berkeley examples.
    rows = []
    for person in range(1,4):
        for phrase in ['hit','key']:
            for step in STEPS:
                key = f'{person:03d}/{step}/{phrase}.wav'
                u,sr = sf.read(DIR/key,always_2d=True)
                x = resample(u.mean(1),sr,44100)
                for y in [x,degrade(x,'medium',person-1,key,key)]:
                    z = measure(resample(y,44100,FS))
                    mid = pd.DataFrame(z['features'][z['support']],columns=FIELDS).median()
                    rows.append(dict(**mid,all_level=z['level_all'],pitch=-12*np.log2(z['f0_all'])))
    data = pd.DataFrame(rows)
    out = []
    for name,direction in [('h1rel',-1),('corrected12',-1),('h12',-1),('tilt',1),
                            ('hf_ratio',1),('pitch',1),('all_level',1)]:
        delta = np.diff(data[name].values.reshape(6,7,2),axis=1).reshape(36,2)*direction
        assert np.isfinite(delta).all()
        for mic in range(2):
            use = np.tile(CHANGES,6)=='weight'
            weight,other = delta[use,mic],delta[~use,mic]
            out.append(dict(path=mic,method=name,correct=(weight>0).sum(),n=len(weight),
                            light_to_medium=(weight[::2]>0).sum(),medium_to_heavy=(weight[1::2]>0).sum(),
                            delta=np.median(weight),other_abs=np.median(abs(other))))
    result = pd.DataFrame(out)
    result.to_csv(DEST/'teachers-cues.csv',index=False)
    print(result.round(3).to_string(index=False))


def run():
    full = pd.read_csv(DEST/'readings.csv')
    df = full[full.path==0]
    ratings(df)
    people = spectra(df)
    rank_tests(df,people,full)
    opposed(df,full)
    transfer()


if __name__=='__main__':
    run()
