"""Check the frozen splits, interpolation, external replay, numerical tables and linked report."""
import re
import sys
import numpy as np
import pandas as pd
from panel47 import KEEP,REMOVED,plan,load
from frames49 import DIR,OLD,intervals,SCHEMES,RATE
from time49 import read,coverage,rated,pack
from fit49 import verify
from replay49 import evaluate
from combined49 import NAMES,ADJUSTED,LEAD
from bias49 import paired,variants


def check(private):
    assert list(REMOVED+1)==[19,24,41,47,56]
    assert len(KEEP)==125 and not np.isin(KEEP,REMOVED).any()
    a = read(OLD/'stack.npz')
    np.testing.assert_array_equal(a['blocks'],plan()[:,KEEP])
    votes,_ = load()
    np.testing.assert_allclose(a['y'],votes[KEEP].mean(1))
    for key in ['profile','bias','phase','lead','adjusted']:
        np.testing.assert_array_equal(read(DIR/(key+'-fit.npz'))['train'],KEEP)
    for n in [2*RATE,10*RATE,10*RATE+1,19*RATE+13,30*RATE,97*RATE+7]:
        for spans in intervals(n).values():
            w = coverage(spans)
            assert (w>0).all() and np.isclose(w.sum(),n)
    for name,count in [('rated',14),('ears',37)]+([('tt',8)] if private else []):
        d = read(DIR/f'time-{name}.npz')
        assert d['p'].shape==(count,dict(rated=2,ears=3,tt=4)[name],8,4,4)
        assert np.isfinite(d['p']).all() and list(d['schemes'])==list(SCHEMES)
        for i in [1,2,3]:
            np.testing.assert_allclose(d['p'][:,:,0,0],d['p'][:,:,0,i])
    for key in ['combined','phase','direction','evidence']:
        d = read(DIR/(key+'.npz'))
        table = pd.read_csv(DIR/(key+'.csv'))
        assert list(d['methods'])==list(table.id)
        np.testing.assert_array_equal(d['keep'],KEEP)
        assert np.isfinite(d['p']).all() and d['p'].min()>=1 and d['p'].max()<=7
        for p,row in zip(d['p'],table.itertuples()):
            for name,value in rated(p[:,:2],a['y']).items():
                assert abs(value-getattr(row,name))<.00001
    d = read(DIR/'combined.npz')
    assert list(d['methods'])==NAMES and (d['seconds']>=10).sum()==14
    orig = a['outer'][:,:,:2].mean(0,dtype=float)
    large = (abs(orig-a['y'][:,None,None])>1).all(2)
    assert large.sum()==7 and large.any(1).sum()==6
    np.testing.assert_array_equal(large,abs(d['p'][0,:,:2]-a['y'][:,None])>1)
    for key,source in [('ears','ears'),('teacher','external')]+([('tt','matched')] if private else []):
        z = read(OLD/f'{source}.npz')['context']
        if key=='teacher':
            z = z[-84:]
        if key=='tt':
            z = z.reshape(8,5,4,25)[:,1].reshape(-1,25)
        x = read(DIR/f'pulse/{key}.npz')['x'].reshape(-1,86)
        p = evaluate(z[:,:3],x,z[:,14],np.expm1(z[:,6]))
        np.testing.assert_allclose(p,d[key][[0,1,NAMES.index(LEAD),NAMES.index(ADJUSTED)]].T,atol=.00001)
    c = read(DIR/'bias-external.npz')
    for i in [0,18,36]:
        data = read(DIR/f'cal/{i}.npz')
        assert np.allclose(data['seconds'][:7],3.) and data['seconds'][7:].min()>=10
        x = pack(data)
        personal = variants(x[7:],x[:7],read(DIR/'bias-fit.npz'),read(DIR/'profile-fit.npz'))
        np.testing.assert_allclose(personal,c['stored'][:,i],atol=.00001)
    if private:
        p = read(DIR/'bias-personal.npz')['stored']
        assert np.isnan(p[:,np.arange(6),np.arange(6)]).all()
        assert paired(p[0])['correct']==paired(p[2])['correct']==116
        np.testing.assert_allclose(paired(p[0])['contrast'],paired(p[2])['contrast'])
    html = (DIR/'index.html').read_text(encoding='utf-8')
    assert html.count('<circle ')==6*125
    for target in re.findall('href="([^"]+)"',html):
        if target.startswith('#'):
            assert 'id="'+target[1:]+'"' in html
        elif not target.startswith('https://'):
            assert (DIR/target).is_file()
    assert len(pd.read_csv(DIR/'shuffled.csv'))==500
    assert len(pd.read_csv(DIR/'synthetic.csv'))==216
    assert len(pd.read_csv(DIR/'cases.csv'))==7
    verify()
    print('0.4.9 checks passed')


if __name__=='__main__':
    check('--private' in sys.argv)
