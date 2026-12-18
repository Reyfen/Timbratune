"""Apply a proposed signed correction only when supported by a separate spectral cue.

This is a post-hoc check. Compare all variants. No optimization on the evaluation data.
"""
from functools import lru_cache
import numpy as np
import pandas as pd
from adaptive411 import ROOT,append,train,panel,examples,pair
from delta411 import picks,forecast
from external411 import prepare
from disagree049 import sample,paths
from hybrid049 import read
from freeze import verify

# Positive values in each column correspond to the hypothesis of greater vocal weight.
# Relative H1 and corrected H1 contrasts decrease, spectral slope becomes less negative.
IDX = [414,419,412,415]
SIGN = np.array([-1.,1.,-1.,-1.])
PRIMARY = 'delta-four'


def oriented(x):
    return x[...,IDX]*SIGN


@lru_cache(None)
def reference():
    # Use only the development edits. Estimate each cue's usual move per semitone
    # from paired shifts vs no-shift resynthesis. No teacher or weight labels used.
    x,_ = panel()
    st = (x[:,3:5,0]-x[:,2:3,0])*12
    y = oriented(x)
    slope = (st[...,None]*(y[:,3:5]-y[:,2:3])).sum((0,1))/(st**2).sum()
    # Downweight cues that change a lot with the microphone.
    scale = np.sqrt(y[:,0].var(0)+((y[:,1]-y[:,0])**2).mean(0)).clip(.01)
    return slope,scale


def support(r):
    slope,scale = reference()
    st = 12*(r[:,1,0]-r[:,0,0])
    diff = oriented(r[:,1])-oriented(r[:,0])
    # Don't extrapolate the ±3 st calibration beyond a six-semitone pair difference.
    z = ((diff-st.clip(-6,6)[:,None]*slope)/scale).clip(-3,3)
    return dict(first=z[:,0],tilt=z[:,1],four=z.mean(1),uncorrected=(diff/scale).clip(-3,3).mean(1))


def evaluate(r,held=-1):
    p = forecast(r,held)
    q = p['tracker']
    cue = support(r)
    out = dict(adjusted=p['adjusted'],tracker=q,full=p['full'],delta=p[picks()[-1]])
    for method in ['full','delta']:
        move = out[method]-q
        for name,value in cue.items():
            out[method+'-'+name] = q+np.where(move*value>0,move,0.)
        gain = np.clip(np.sign(move)*cue['four']/.5,0,1)
        out[method+'-soft'] = q+gain*move
    # Follow-up after examining failures on the four devices. Give up the correction
    # outside the range covered by the ±3 semitone pitch edits of individual takes.
    # This applies to the measured difference, not a known edit or a label.
    st = abs(12*(r[:,1,0]-r[:,0,0]))
    x = ((st-3)/3).clip(0,1)
    fade = 1-x*x*(3-2*x)
    for name in ['delta','delta-first','delta-four','delta-uncorrected','full']:
        out[name+'-limited'] = q+fade*(out[name]-q)
    return out


def controls():
    yield from prepare()
    _,frame,people = sample()
    np.testing.assert_array_equal(frame.id.to_numpy(),read('vctk')['id'])
    frame['row'] = np.arange(len(frame))
    m1,m2 = paths(frame,'023')
    x = append(*examples('vctk'),train()[0])
    yield 'VCTK','mic',-1,pair(x[m1.loc[people,'row']],x[m2.loc[people,'row']])


def collect():
    records = []
    for group,path,held,r in controls():
        results = evaluate(r,held)
        reverse = evaluate(r[:,::-1],held)
        for k,v in results.items():
            np.testing.assert_allclose(v,-reverse[k],atol=1.e-9)
        assert np.isfinite(list(results.values())).all()
        f = pd.DataFrame(results)
        f['group'],f['path'],f['person'] = group,path,held
        f['i'] = np.arange(len(f))
        f['step'] = 12*(r[:,1,0]-r[:,0,0])
        records.append(f)
    table = pd.concat(records,ignore_index=True)
    ref = pd.read_csv(ROOT/'transfer-pairs.csv')
    test = table[table.group!='VCTK'].reset_index(drop=True)
    for k in ['group','path','person','i']:
        np.testing.assert_array_equal(ref[k],test[k])
    for k in ['adjusted','tracker','full','delta']:
        np.testing.assert_allclose(test[k],ref[k if k!='delta' else picks()[-1]],atol=1.e-8)
    table.to_csv(ROOT/'rule-pairs.csv',index=False)
    return table,list(results)


def summarize(table,names):
    rows = []
    delta = []
    for k in names:
        def group(a,b):
            return table[(table.group==a)&(table.path==b)][k].to_numpy()
        native = group('VVD','weight-native')
        sim = group('VVD','weight-virtual')
        t = group('devices','original').reshape(8,4)
        one = group('VCTK','mic')
        r = dict(name=k,native=(native>0).sum(),sim=(sim>0).sum(),both=((native>0)&(sim>0)).sum(),
                 clear=((native>.1)&(sim>.1)).sum(),contrast=(native.mean()+sim.mean())/2,
                 mic=abs(native-sim).mean(),tt=(t>0).sum(),ttFour=(t>0).all(1).sum(),
                 ttGap=np.ptp(t,axis=1).mean(),ttChange=t.mean(),real=abs(one).mean(),
                 ds=(group('DSFD','native')>0).sum(),dsSim=(group('DSFD','sim')>0).sum())
        for edit in ['praat','rubber']:
            for a in ['VVD','DSFD','devices']:
                v = group(a,edit+'-against')
                r[a+edit] = (v>0).sum()
                sub = table[(table.group==a)&(table.path==edit+'-against')&(table.step>2)]
                r[a+edit+'Opposed'] = (sub[k]>0).sum()
        for attr in ['pitch','size']:
            r[attr] = np.mean([abs(group('VVD',attr+'-'+s)).mean() for s in ['native','virtual']])
        for path in ['words','mic','close','pops','world','praat','rubber']:
            r['ears_'+path] = abs(group('EARS',path)).mean()
        rows.append(r)
        for (src,path),f in table.groupby(['group','path']):
            if src in ['VCTK','EARS','effort'] or path.startswith(('pitch','size')):
                continue
            delta.append(dict(name=k,source=src,path=path,n=len(f),right=(f[k]>0).sum(),
                              changed=(abs(f[k]-f.tracker)>1.e-8).sum(),
                              gained=((f[k]>0)&(f.tracker<=0)).sum(),lost=((f[k]<=0)&(f.tracker>0)).sum(),
                              above10=(f[k]>.10).sum(),contrast=f[k].mean()))
    scores = pd.DataFrame(rows).set_index('name')
    scores['scale'] = scores.at['tracker','contrast']/scores.contrast
    assert (scores.scale>0).all()
    for k in ['mic','ttGap','ttChange','real','pitch','size','ears_world','ears_praat',
              'ears_rubber','ears_words','ears_close','ears_pops','ears_mic']:
        scores[k+'Equal'] = scores[k]*scores.scale
    scores.to_csv(ROOT/'rule.csv')
    pd.DataFrame(delta).to_csv(ROOT/'rule-changes.csv',index=False)
    print(scores[['native','sim','both','clear','tt','VVDpraat','VVDrubber','DSFDpraat','DSFDrubber',
                  'contrast','realEqual','ttGapEqual']].round(3).to_string())


if __name__=='__main__':
    verify()
    summarize(*collect())
