"""Follow-up diagnostics after seeing the initial VCTK-RVA Thin result. No parameters fitted."""
from freeze import KEYS,DEST,verify
from external049 import attributes,votes,examples,MODELS,direction,pairs
import numpy as np
import pandas as pd


def audit(x,links):
    z = links[links.left.isin(x.index)&links.right.isin(x.index)]
    a = z[z.attr=='Thin'].copy()
    rows = []
    for attr in ['Bright','Slim','Coarse','Rich']:
        both = a.merge(z[z.attr==attr],on='pair')
        rows.append(dict(label=attr,shared=len(both),same=(both.left_x==both.left_y).sum(),
                         opposite=(both.left_x==both.right_y).sum()))
    pd.DataFrame(rows).to_csv(DEST/'shared-labels.csv',index=False)
    left,right = x.loc[a.left].reset_index(),x.loc[a.right].reset_index()
    gap = right.st-left.st
    has_bright = a.pair.isin(z[z.attr=='Bright'].pair).to_numpy()
    strata = {'all':np.ones(len(a),bool),'opposed':gap<-2,'near':abs(gap)<=2,'aligned':gap>2,
              'also-bright':has_bright,'other-thin':~has_bright,'tight':abs(gap)<=.5}
    records = []
    for key,mask in strata.items():
        d = dict(subset=key,n=mask.sum())
        for k in MODELS:
            diff = (left[k]-right[k])[mask]
            d[k] = direction(diff).sum()
        change = (right.bright-left.bright)[mask]
        d.update(other_agrees=(change>0).sum(),other_tied=(change==0).sum(),other_opposes=(change<0).sum())
        records.append(d)
    pd.DataFrame(records).to_csv(DEST/'thin-pitch.csv',index=False)
    # Check whether high-degree speakers entirely account for the difference between estimates.
    raw = direction((left[MODELS]-right[MODELS]).to_numpy())
    rows = []
    for speaker in sorted(set(a.left)|set(a.right)):
        remove = (a.left==speaker)|(a.right==speaker)
        rows.append(raw[~remove.to_numpy()].mean(0))
    estimates = np.stack(rows)
    pd.DataFrame(dict(model=MODELS,low=estimates.min(0),high=estimates.max(0),
                      delta_low=(estimates-estimates[:,:1]).min(0),
                      delta_high=(estimates-estimates[:,:1]).max(0))).to_csv(DEST/'influence.csv',index=False)


def details(x,corpus):
    rows = []
    y = x.bright.to_numpy()
    i,j = np.where(y[None,:]-y[:,None]>=1.)
    diff = x.st.to_numpy()[j]-x.st.to_numpy()[i]
    bright = y[j]>=4.5
    info = dict(corpus=corpus)
    for k,m in [('tight',abs(diff)<=.5),('tight-bright',(abs(diff)<=.5)&bright),
                ('opposed',diff<-2),('opposed-bright',(diff<-2)&bright),('aligned',diff>2)]:
        pairs(rows,info,x,i[m],j[m],-1,k,bootstrap=k.startswith('tight'))
    # A separate greedy match removes reuse of endpoints. No model outputs affect matching.
    for key,mask in [('disjoint',abs(diff)<=2),('disjoint-bright',(abs(diff)<=2)&bright)]:
        seen = set()
        indices = []
        for n in np.argsort(abs(diff),kind='stable'):
            if mask[n] and i[n] not in seen and j[n] not in seen:
                indices.append(n)
                seen.update([i[n],j[n]])
        assert len(indices)*2==len(seen)
        pairs(rows,info,x,i[indices],j[indices],-1,key,bootstrap=False)
    return rows


def run():
    lock = verify()
    files = []
    for corpus in ['vctk','libri']:
        x = examples(corpus,lock)['long'].join(votes()).sort_index()
        assert x.bright.notna().all()
        if corpus=='vctk':
            audit(x,attributes())
        files.extend(details(x,corpus))
    pd.DataFrame(files).to_csv(DEST/'brightness-checks.csv',index=False)


if __name__=='__main__':
    run()
