"""Audit forced choices, vote fragility and all compatible medium partners. No new fits here."""
import pandas as pd
import numpy as np
from blind411 import ROOT,MODES,KEEP,OUT
from matrix46 import load
from anchor410 import development
from pulse49 import PULSE

# Score each cue in a fixed hypothesized direction for light, before looking at pair results.
SIGNS = {'f0':1,'corrected12':1,'h12':1,'h1rel':1,'h1a3':1,'tilt':-1,'low_high':1,
         'interharmonic':1,'contact':-1,'breath':1,'naq_proxy':1,'flow_h12':1,'closing_width':1,
         'f0_motion':1,'sharp':-1}


def audit():
    votes,_ = load()
    base = development()
    with np.load(OUT/'weight0410/heldout.npz') as data:
        p = data['center-and-mic']
    prev = pd.read_csv(OUT/'weight046/light-study/readings.csv')
    chosen = pd.read_csv(ROOT/'pairs.csv')
    rows,summary,meta = [],[],[]
    for path,mode in enumerate(MODES):
        f = prev[prev.path==path].set_index('number').loc[KEEP].copy()
        f['score'] = p[:,path]
        for j,k in enumerate(PULSE):
            f[k] = base['pulse'][:,path,j]
        y = f.ref.to_numpy()
        np.testing.assert_allclose(y,base['y'])
        q = chosen[chosen.path==path]
        first = set(zip(np.where(q.answer=='L',q.left,q.right),np.where(q.answer=='L',q.right,q.left)))
        mid = f.score.between(3.4,4.6,inclusive='left')
        for i in f.index[mid&(y<3.4)]:
            use = mid&(y>=3.4)&(y<4.6)&(abs(f.score-f.at[i,'score'])<=.05)
            for j in f.index[use]:
                v,w = votes[i],votes[j]
                u = (v.sum()-v)/3
                h = (w.sum()-w)/3
                r = dict(mode=mode,light=i,medium=j,chosen=(i,j) in first,scoreGap=abs(f.score[i]-f.score[j]),
                         pitchGap=abs(12*np.log2(f.pitch[i]/f.pitch[j])),
                         bothLong=min(f.seconds[i],f.seconds[j])>=10,unanimous=(v<3.4).all() and (w>=3.4).all(),
                         strict=(u<3.4).all() and ((h>=3.4)&(h<4.6)).all(),
                         robust=u.max()<h.min(),lightVotes='-'.join(map(str,v.astype(int))),
                         mediumVotes='-'.join(map(str,w.astype(int))))
                for k,sign in SIGNS.items():
                    r[k]=(f.at[i,k]-f.at[j,k])*sign
                rows.append(r)
    a = pd.DataFrame(rows)
    a.to_csv(ROOT/'partners.csv',index=False)
    for mode in MODES:
        f = a[a['mode']==mode]
        for name,g in [('chosen',f[f.chosen]),('all',f),('close',f[f.pitchGap<=2]),('robust',f[f.robust])]:
            meta.append(dict(mode=mode,scope=name,n=len(g),light=g.light.nunique(),medium=g.medium.nunique(),
                             long=g.bothLong.sum(),strict=g.strict.sum(),robust=g.robust.sum(),
                             unanimous=g.unanimous.sum(),pitch=g.pitchGap.mean()))
            if len(g)==0:
                continue
            for k,sign in SIGNS.items():
                z = g[[k,'light']].dropna()
                prob = (.5+.5*np.sign(z[k])).groupby(z.light).mean()
                summary.append(dict(mode=mode,scope=name,metric=k,direction=sign,n=len(z),people=len(prob),
                                    right=(z[k]>0).sum(),fraction=prob.mean(),median=z[k].median()*sign))
    pd.DataFrame(meta).to_csv(ROOT/'overlap.csv',index=False)
    s = pd.DataFrame(summary)
    s.to_csv(ROOT/'cues.csv',index=False)
    print(s.pivot(index='metric',columns=['mode','scope'],values='fraction').round(2).to_string())


if __name__=='__main__':
    audit()
