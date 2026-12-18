"""Evaluate acoustic-only blends separately on each judgment and stability control."""
import numpy as np
import pandas as pd
from external049 import draws,examples,direction
from freeze import verify
from disagree049 import ROOT,sample,trace,paths,diff,SENTENCES
from hybrid049 import read
from panel47 import objective
from assess48 import actual,controls,teacher


def load():
    a,f,ids = sample()
    t = trace(a,f)
    z = read('vctk')
    np.testing.assert_array_equal(f.id,z['id'])
    pred = read('vctk-pred')
    np.testing.assert_allclose(f.adjusted,pred.pop('adjusted'))
    return t,pd.concat([f,pd.DataFrame(pred)],axis=1),ids,['adjusted',*pred]


def evaluate(t,f,ids,names):
    x,y = paths(f,'023')
    d,e = [diff(t,x,names).values for x in (x,y)]
    assert not (d==0).any() and not (e==0).any()
    a,b = d>0,e>0
    both = a&b
    flip = a!=b
    movement = abs(x.loc[ids,names]-y.loc[ids,names]).values
    results = dict(mic1=a.sum(0),mic2=b.sum(0),both=both.sum(0),flips=flip.sum(0),
                   added=(flip&~flip[:,:1]).sum(0),removed=(~flip&flip[:,:1]).sum(0),
                   gain=(both&~both[:,:1]).sum(0),loss=(~both&both[:,:1]).sum(0),
                   severe1=(d<-.5).sum(0),severe2=(e<-.5).sum(0),gap=movement.mean(0),
                   tail=np.quantile(movement,.9,axis=0),spread=x.loc[ids,names].std().values,
                   pairContrast=abs(d).mean(0))
    for label,mask in [('win',t.legacy_only),('opposed',t.pitch_group=='opposed'),
                       ('similar',t.pitch_group=='near'),('aligned',t.pitch_group=='aligned'),
                       ('op28',t.legacy_only&(t.pitch_group=='opposed')),
                       ('op10',t.repeat_win&(t.pitch_group=='opposed')),('rep',t.repeat_win)]:
        results[label+'1'] = a[mask].sum(0)
        results[label+'2'] = b[mask].sum(0)
        results[label+'Both'] = both[mask].sum(0)
        results[label+'Margin'] = ((d[mask]+e[mask])*.5).mean(0)
    # Pool paired alternative texts per pair. Require the exact same texts for both endpoints and mics.
    r = np.stack([[diff(t,v,names).values for v in paths(f,s)] for s in SENTENCES])
    ok = np.isfinite(r).all((1,3))
    assert ok.sum()==1446
    pool = ok.sum(0)>=3
    assert pool.sum()==304
    r = np.where(ok[:,None,:,None],r,np.nan)
    p,q = np.nanmean(r[:,:,pool],axis=0)
    results.update(other1=(p>0).sum(0),other2=(q>0).sum(0),otherBoth=((p>0)&(q>0)).sum(0),
                   otherFlips=((p>0)!=(q>0)).sum(0),otherOpBoth=((p>0)&(q>0))[t.pitch_group[pool]=='opposed'].sum(0),
                   sentenceBoth=((r>0).all(1)).sum((0,1)),sentenceFlips=((r[:,0]>0)!=(r[:,1]>0)).sum((0,1)))
    return pd.DataFrame(results,index=names)


def other(names):
    d = read('dev')
    pred = read('dev-pred')
    edits = read('edit-pred')
    ears = read('ears-pred')
    tt = read('tt-pred')
    teachers = read('teacher-pred')
    y = d['y']
    rows = []
    for key in names:
        p = pred[key]
        err = abs(p-y[:,None])
        s = dict(id=key,mae=err.mean(),cost=objective(p,y[:,None],(3,3,0)).mean(),light=err[y<3.4].mean(),
                 heavy=err[y>=4.6].mean(),long=err[d['seconds']>=10].mean(),big=(err>1).sum(),
                 simulated=abs(p[:,0]-p[:,1]).mean(),clean=err[:,0].mean(),degraded=err[:,1].mean())
        if key in edits:
            z = edits[key]
            s.update(pitchEdit=abs(z[:,3:5]-z[:,2:3]).mean(),tractEdit=abs(z[:,6:]-z[:,2:3]).mean())
            s.update({'teacher_'+k:v for k,v in teacher(teachers[key].reshape(3,2,7,2)).items()})
        s.update(controls(ears[key].reshape(37,10)))
        s.update(actual(tt[key].reshape(8,4)))
        rows.append(s)
    return pd.DataFrame(rows).set_index('id')


def audiobooks(names):
    from external049 import votes
    data = read('libri')
    x = examples('libri',verify())['long'].join(votes())
    np.testing.assert_array_equal(x.id,data['id'])
    p = read('libri-pred')
    values = np.stack([p[key] for key in names],axis=1)
    b = x.bright.to_numpy()
    i,j = np.where(b[None,:]-b[:,None]>=1.)
    gap = x.st.values[i]-x.st.values[j]
    near = abs(gap)<=2
    assert near.sum()==25124 and (gap>2).sum()==11991
    results = {}
    for key,mask in [('books',np.ones(len(i),bool)),('bookNear',near),('bookBright',near&(b[j]>=4.5)),
                     ('bookOpposed',gap>2)]:
        v = np.zeros(len(names))
        for start in range(0,len(i),4096):
            sub = np.flatnonzero(mask[start:start+4096])+start
            v += direction(values[i[sub]]-values[j[sub]]).sum(0)
        results[key] = v/mask.sum()
    return pd.DataFrame(results,index=names)


def run():
    t,f,ids,names = load()
    scores = evaluate(t,f,ids,names).join(other(names)).join(audiobooks(names))
    b = scores.iloc[0]
    assert (b.mic1,b.mic2,b.both,b.flips)==(135,119,110,34)
    scores['primary'] = ((scores.mic1>b.mic1)&(scores.mic2>b.mic2)&(scores.both>b.both)&
                         (scores.opposedBoth>b.opposedBoth)&(scores.gap<=b.gap)&(scores.flips<=b.flips))
    scores.to_csv(ROOT/'screen.csv',index_label='model')
    print('Real mic and ordering checks',scores.primary.sum(),'of',len(scores)-1)


if __name__=='__main__':
    run()
