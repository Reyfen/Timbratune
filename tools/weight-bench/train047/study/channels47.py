"""Inspect fixed predictions and acoustic measures after channel and source interventions."""
import numpy as np
import pandas as pd
from cohorts47 import read,S,group,GROUPS,EXTRA
from source47 import CACHE,FIELDS
from channels import NAMES
from rooms import EXTRA as ROOMS
from unseen_rooms import TEST
from light_intervene46 import TRIALS
from grid import ROOT


def main():
    a = read('readers').query('path==0')
    j = np.stack([np.load(CACHE/f'{i}.npz')['vals'] for i in a.number])
    ok = np.stack([np.load(CACHE/f'{i}.npz')['valid'] for i in a.number])
    scores = np.load(ROOT/'unseen-scores.npz')['hard']
    trials = np.load(ROOT/'light-study/trial-scores.npz')['hard']
    angles = np.load(ROOT/'angle-scores.npz')['hard'][:,15:]
    assert angles.shape==(130,18)
    p = np.c_[scores,trials[:,15:]]
    q = np.stack([np.load(CACHE/f'{i}.npz')['frequency'] for i in a.number])
    np.testing.assert_allclose(p[:,0],a.score)
    keys = ['raw12','lp16','h1r','h1raw','tilt','rough','comb','h1_4','h1_10']
    for k in ['lp16','raw12']:
        np.testing.assert_allclose(j[:,0,FIELDS.index(k)],a['corrected12' if k=='lp16' else 'h12'],atol=1.e-5)
    changes,profiles = [],[]
    cases = NAMES+ROOMS+TEST+TRIALS
    broad = lambda z:np.digitize(z,[3.4,4.6])
    detail = {}
    for i,tag in enumerate(cases):
        ref = 0 if i<=25 or tag=='gain_down' else 25
        for g in GROUPS+['near_heavy']+EXTRA:
            use = group(a,g)
            before,after = p[use,ref],p[use,i]
            target = a.ref.values[use]
            valid = use&ok[:,i]&ok[:,ref]
            record = dict(group=g,case=tag,base=cases[ref],n=use.sum(),usable=valid.sum(),median=np.median(after),
                    delta=np.median(after-before),mad=np.mean(abs(after-before)),mae=np.mean(abs(target-after)),
                    lighter=(after<before).sum(),heavier=(after>before).sum(),light=(after<3.4).sum(),
                    stable=(broad(after)==broad(before)).sum(),heavy=(after>=4.6).sum(),
                    pitch=np.median(12*np.log2(q[valid,i]/q[valid,ref])))
            for key in keys:
                z = j[valid,:,FIELDS.index(key)]
                record[key] = np.median(z[:,i]-z[:,ref])
                record[key+'_abs'] = np.median(abs(z[:,i]-z[:,ref]))
            changes.append(record)
        detail['model_'+tag] = p[:,i]
        detail['valid_'+tag] = ok[:,i]
        for k in ['lp16','h1r']:
            detail[k+'_'+tag] = j[:,i,FIELDS.index(k)]
    for name,m in [('rooms',scores[:,15:]),('angles',angles),('close',scores[:,4:5]),
                   ('bursts',scores[:,5:6]),('mic',scores[:,1:2])]:
        detail[name+'_light_count'] = (m<3.4).sum(1)
        detail[name+'_min'] = m.min(1)
        detail[name+'_max'] = m.max(1)
        detail[name+'_span'] = np.ptp(m,axis=1)
        for g in GROUPS+['near_heavy']+EXTRA:
            use = group(a,g)
            truth = a.ref.values[use,None]
            raw = a.score.values[use,None]
            shifted = m[use]
            light = shifted<3.4
            profiles.append(dict(group=g,case=name,people=use.sum(),n=shifted.size,
                         mae=abs(shifted-truth).mean(),mae_base=abs(raw-truth).mean(),
                         light=light.sum(),changed=(broad(shifted)!=broad(raw)).sum(),
                         all_light=light.all(1).sum(),ever_light=light.any(1).sum(),
                         median_delta=np.median(np.median(shifted-raw,1)),
                         typical_range=np.median(np.ptp(shifted,axis=1))))
    pd.DataFrame(changes).to_csv(S/'changes.csv',index=False)
    pd.DataFrame(profiles).to_csv(S/'environments.csv',index=False)
    pd.DataFrame(detail).assign(code=a.code).to_csv(S/'effects.csv',index=False)
    print(pd.DataFrame(profiles).query("case in ['rooms','angles'] and group in @GROUPS").round(3).to_string(index=False))


if __name__=='__main__':
    main()
