"""Trace fixed human Thin decisions across microphones, texts and release components."""
import numpy as np
import pandas as pd
from external049 import attributes,votes,examples
from freeze import DEST,verify
from frames032 import ROOT

SENTENCES = ['003','008','011','019','021']


def sample():
    lock = verify()
    group = examples('vctk',lock)
    x,y = group['long'],group['long-mic2']
    pairs = attributes()
    a = pairs[(pairs.attr=='Thin')&pairs.left.isin(x.index)&pairs.right.isin(x.index)].reset_index(drop=True)
    endpoints = set(a.left)|set(a.right)
    assert len(a)==307 and len(endpoints)==79 and endpoints<=set(y.index)
    f = pd.read_csv(DEST/'vctk-scores.csv')
    assert f.lock.eq(lock).all()
    f = f.merge(pd.read_csv(ROOT/'frames.csv'),on='id',validate='one_to_one',how='left')
    assert f.legacy.notna().all()
    f['sentence'],f['device'] = f.id.str.split('_').str[1],f.id.str.split('_').str[2]
    f['st'] = 12*np.log2(f.pitch)
    f = f.join(votes(),on='speaker')
    return a,f,y.index


def paths(f,s):
    return [f[(f.sentence==s)&(f.device==mic)].set_index('speaker') for mic in ['mic1','mic2']]


def diff(a,x,cols):
    return pd.DataFrame(x[cols].reindex(a.left).to_numpy()-x[cols].reindex(a.right).to_numpy(),
                        columns=cols,index=a.index)


def trace(a,f):
    keys = ['legacy','adjusted','phase','st','raw','c1','c2','c3','median','half1','half2','bright','f3']
    d,e = [diff(a,x,keys) for x in paths(f,'023')]
    win = (d.legacy>0)&(d.adjusted<0)
    opposed = d.st>2
    near = d.st.abs()<=2
    out = a.join(d.add_suffix('_mic1')).join(e.add_suffix('_mic2'))
    out['pitch_group'] = np.select([opposed,near],['opposed','near'],'aligned')
    out['legacy_only'] = win
    out['repeat_win'] = win&(e.legacy>0)&(e.adjusted<0)
    assert win.sum()==94 and (win&opposed).sum()==28 and out.repeat_win.sum()==47
    # Fixed pairs. Require common support on both channels of a second sentence.
    repeats = np.stack([[diff(a,x,keys[:2]).values for x in paths(f,s)] for s in SENTENCES])
    common = np.isfinite(repeats).all(axis=(1,3))
    count = common.sum(0)
    out['texts'] = count
    for i,name in enumerate(keys[:2]):
        u = repeats[:,:,:,i]
        for j in range(2):
            out[name+f'_other_mic{j+1}'] = (common&(u[:,j]>0)).sum(0)
        out[name+'_other_both'] = (common&(u>0).all(1)).sum(0)
        out[name+'_other_flips'] = (common&((u[:,0]>0)!=(u[:,1]>0))).sum(0)
    out.to_csv(ROOT/'pairs.csv',index=False)
    groups = {'all':a.index>=0,'opposed':opposed,'near':near,'aligned':d.st<-2,
              'new_only':(d.legacy<0)&(d.adjusted>0),'legacy_only':win,'lost':win&(e.legacy<0),
              'kept':win&(e.legacy>0),'opposed94':win&opposed,'near94':win&near,'aligned94':win&(d.st<-2),
              'opposed10':win&opposed&(e.legacy>0),'opposed18':win&opposed&(e.legacy<0),
              'repeat47':out.repeat_win}
    rows = []
    for key,mask in groups.items():
        t = out[mask]
        i,j = d[mask],e[mask]
        involved = pd.concat([t.left,t.right]).value_counts()
        record = dict(group=key,n=len(t),speakers=len(involved),max_use=involved.max(),
                      old1=(i.legacy>0).sum(),old2=(j.legacy>0).sum(),new1=(i.adjusted>0).sum(),
                      new2=(j.adjusted>0).sum(),repeat=t.repeat_win.sum(),both_halves=((i.half1>0)&(i.half2>0)).sum(),
                      median_ok=(i['median']>0).sum(),raw_ok=(i.raw>0).sum(),
                      bright_agree=(i.bright<0).sum(),bright_disagree=(i.bright>0).sum(),
                      strong_wrong=(i.adjusted<-.5).sum(),phase_right=(i.phase>0).sum(),
                      margin=i.adjusted.median(),legacy_margin=i.legacy.median(),pitch=i.st.median(),
                      full=(t.texts==5).sum(),other=t.texts.sum())
        for name in keys[:2]:
            record.update({k:t[k].sum() for k in t if k.startswith(name+'_other')})
            record[name+'_majority'] = (t[name+'_other_both']*2>t.texts).sum()
        for var in ['legacy','raw','c1','c2','c3','adjusted','st']:
            record[var+'_shift'] = (j[var]-i[var]).mean()
            record[var+'_mean'] = i[var].mean()
        rows.append(record)
    pd.DataFrame(rows).to_csv(ROOT/'diagnostics.csv',index=False)
    return out


if __name__=='__main__':
    a,f,ids = sample()
    t = trace(a,f)
    print(t[t.legacy_only].groupby('pitch_group').size())
    print(f.groupby('sentence').seconds.agg(['median','min','max']))
