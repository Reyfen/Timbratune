"""Cohort spectra with equal speaker weighting, resonance bins, timing and matched excerpts."""
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from light_audio46 import read as earlier,waves
from cohorts47 import read,S,group,dense,previous,GROUPS
from audio46 import FS


def profiles(df):
    curves,records,bins,segments = [],[],[],[]
    for mic,g in df.groupby('path'):
        g = g.reset_index(drop=True)
        people = {}
        for i in g.number:
            raw = earlier(i,mic)
            data = previous(i,mic)
            m = raw['support']
            for name in ['raw','adjusted','spectrum']:
                x = raw[name][m]
                if name=='spectrum':
                    # Use 62.5 Hz bands below 5 kHz and medians across the recording.
                    values = 10*np.log10((10**(x[:,:640].reshape(len(x),80,8)/10)).mean(2))
                else:
                    values = x-x[:,:1]
                vec = np.median(values,axis=0)
                people.setdefault(name,[]).append(vec)
                records.append(dict(path=mic,number=i,group=g.cohort.iloc[i],metric=name,
                             **{str(k):x for k,x in enumerate(vec)}))
            if mic==0:
                u = data[data.use&data.f1.notna()&data.f2.notna()]
                for flag,mask in [('highF1',u.f1>=500),('lowF1',u.f1<500),('highF2',u.f2>=1550),('lowF2',u.f2<1550),
                               ('closeH2',abs(u.f1-2*u.f0)<100),('farH2',abs(u.f1-2*u.f0)>=100),
                               ('quiet',u.level< -6),('strong',u.level>=-6)]:
                    a = u[mask]
                    if len(a)<5:
                        continue
                    bins.append(dict(number=i,code=g.code.iloc[i],group=g.cohort.iloc[i],selection=flag,n=len(a),
                              **a[['f0','corrected12','h12','h1rel','hf_ratio','tilt','comb']].median().to_dict()))
            d = dense(i,mic)
            d = d[d.standard]
            for k,sub in d.groupby(np.floor(d.time*2).astype(int)):
                if len(sub)>=5:
                    segments.append(dict(path=mic,number=i,code=g.code.iloc[i],group=g.cohort.iloc[i],start=k/2,
                            n=len(sub),**sub[['corrected','rel','f0','high','comb','tilt']].median().to_dict()))
        for name,blocks in people.items():
            arrays = np.stack(blocks)
            for tag in GROUPS+['all_nearby','all_medium','all_heavy']:
                sub = arrays[group(g,tag)]
                for k,v in enumerate(sub.T):
                    low,mid,high = np.quantile(v,[.25,.5,.75])
                    curves.append(dict(path=mic,group=tag,metric=name,bin=k,low=low,median=mid,high=high))
    pd.DataFrame(curves).to_csv(S/'spectral-curves.csv',index=False)
    pd.DataFrame(records).to_csv(S/'reader-curves.csv',index=False)
    pd.DataFrame(bins).to_csv(S/'vowel-bins.csv',index=False)
    pd.DataFrame(segments).to_csv(S/'segments.csv',index=False)
    # Differences between matched resonance regions within a person.
    rows = []
    b = pd.DataFrame(bins)
    for key in ['corrected12','h12','h1rel','tilt','hf_ratio']:
        p = b.pivot(index='number',columns='selection',values=key)
        for tag in GROUPS+['all_light','all_nearby','all']:
            take = p.reindex(g.number[group(g,tag)])
            for j,k in [('highF1','lowF1'),('highF2','lowF2'),('closeH2','farH2'),('strong','quiet')]:
                change = (take[j]-take[k]).dropna()
                rows.append(dict(group=tag,measure=key,comparison=j+'-'+k,n=len(change),
                         median=change.median(),typical=abs(change).median(),high=abs(change).quantile(.90)))
    pd.DataFrame(rows).to_csv(S/'vowel-effects.csv',index=False)


def broadband(a):
    rows = []
    for r in a.itertuples():
        i = r.number
        x = next(waves(i))
        d = dense(i)
        ix = np.rint(d.time.to_numpy()*FS).astype(int)
        u = x[ix[:,None]+np.arange(-400,400)]
        z = abs(np.fft.rfft((u-u.mean(1,keepdims=True))*np.hanning(800),2048))**2
        f = np.fft.rfftfreq(2048,1/FS)
        def band(lo,hi):
            return 10*np.log10(z[:,(f>=lo)&(f<hi)].mean(1)+1.e-16)
        # Compare spectral shape only within each activity stratum, never infer device type.
        for tag,mask in [('periodic',d.standard),('aperiodic',(d.cmnd>=.4)&(d.level> -32)),
                         ('quiet',(d.level<=-32)&(d.level>=-65))]:
            if mask.sum()<5:
                continue
            def gap(l,h,l2,h2):
                return np.median((band(l,h)-band(l2,h2))[mask])
            rows.append(dict(code=r.code,group=r.cohort,stratum=tag,n=mask.sum(),
                         sub=gap(40,100,100,220),low=gap(100,220,220,440),
                         low_mid=gap(100,320,320,640),mid=gap(320,640,640,1280),
                         presence=gap(2500,4000,400,1200),upper=gap(5000,6900,2500,4000)))
    b = pd.DataFrame(rows)
    for col in ['sub','low','low_mid','mid','presence','upper']:
        b[col+'_pct'] = b.groupby('stratum')[col].rank(pct=True)
    b.to_csv(S/'broadband.csv',index=False)


def excerpts(a):
    # Every center matches the anchor independently. No use of spectra or model score in the cost.
    groups = []
    for tag in GROUPS:
        blocks = []
        for i in a.number[group(a,tag)]:
            v = previous(i)
            keep = v.use&v.f1.notna()&(v.time>.36)&(v.time<a.seconds.iloc[i]-.36)
            q = v[keep].copy()
            q['number'] = i
            q['frame'] = q.index
            q['group'] = tag
            blocks.append(q)
        groups.append(pd.concat(blocks,ignore_index=True))
    def select(blocks):
        def vec(g):
            return np.c_[12*np.log2(g.f0)/1.5,g.f1/120,g.f2/250,g.f3/350,g.level/4]
        best = None
        for anchor in range(len(blocks)):
            base = vec(blocks[anchor])
            cost = np.zeros(len(base))
            choices = []
            for block in blocks:
                x = vec(block)
                distances = cdist(base,x)
                distances[cdist(base,x,'chebyshev')>1] += 1000
                ids = distances.argmin(1)
                cost += distances[np.arange(len(base)),ids]
                choices.append(ids)
            row = cost.argmin()
            if best is None or cost[row]<best[0]:
                best = (cost[row],anchor,pd.DataFrame([g.iloc[k[row]] for g,k in zip(blocks,choices)]))
        score,anchor,result = best
        result['anchor'] = np.arange(len(result))==anchor
        result['cost'] = score
        return result
    joint = select(groups)
    examples = [joint.assign(set='five')]
    for key,ids in [('identical_votes',[46,53,55]),('detected_missed',[67,53])]:
        blocks = [pd.concat(groups).query('number==@i') for i in ids]
        if all(len(x)>0 for x in blocks):
            examples.append(select(blocks).assign(set=key))
    p = pd.concat(examples,ignore_index=True)
    assert p.cost.max()<1000
    p['code'] = [f'R{i+1:03d}' for i in p.number]
    p.to_csv(S/'examples.csv',index=False)
    print(p[['set','code','group','time','f0','f1','f2','f3','level','corrected12','cost']].round(2).to_string(index=False))


if __name__=='__main__':
    data = read('readers')
    originals = data.query('path==0')
    profiles(data)
    broadband(originals)
    excerpts(originals)
