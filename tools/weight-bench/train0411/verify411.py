"""Regression checks for the 0.4.11 study and review, including the archived side imbalance."""
from html.parser import HTMLParser
import json
import re
import numpy as np
from PIL import Image
from freeze import verify
from report411 import csv,ROOT,OUT,BASE,models,encode
from hybrid049 import read


class Links(HTMLParser):
    def handle_starttag(self,tag,attrs):
        a = dict(attrs)
        if tag=='a' and not a['href'].startswith('#'):
            assert (ROOT/a['href']).is_file()
        if tag=='script':
            assert not a.get('src')


def review():
    page = (ROOT/'index.html').read_text(encoding='utf-8')
    Links().feed(page)
    payload = re.search(r'<script id="study" type="application/json">(.*?)</script>',page).group(1)
    data = json.loads(payload)
    assert data==encode()
    original = csv('pairs').set_index('trial')
    assert len(original)==len(data['pairs'])==15
    assert (original.gap<=.05).all() and (original[original.path==0].answer=='R').all()
    assert data['pairs'][0]['id']=='N7'
    for mode,n in [(0,7),(1,8)]:
        g = original[original.path==mode]
        assert len(g)==n and (g.raw==g.answer).sum()==4 and (g.controlled==g.answer).sum()==5
        assert len(set(g.left)|set(g.right))==2*n
        tests = [t for t in data['pairs'] if t['id'] in g.index]
        assert abs(sum(t['sides'][0]['light'] for t in tests)-n/2)<=.5
        for t in tests:
            assert sum(s['light'] for s in t['sides'])==1
            r = g.loc[t['id']]
            assert all(t['sides'][t[k]]['side']==r[k] for k in ['raw','controlled'])
            for s in t['sides']:
                assert s['light']==(s['y']<3.4)
                assert 3.4<=s['p']<4.6
                assert len(s['votes'])==4 and np.mean(s['votes'])==s['y']
            for name,size in [('raw',(1220,278)),('controlled',(1220,394)),
                              ('whole-L',(1400,257)),('whole-R',(1400,257))]:
                with Image.open(ROOT/'blind'/(t['id']+'-'+name+'.png')) as im:
                    assert im.size==size
                    im.verify()
    assert ((original.secondsL>=10)&(original.secondsR>=10)).sum()==1
    assert len(data['y'])==125 and set(data['scores'])==set(models())


def panel():
    d = read('dev')
    y = d['y']
    assert d['blocks'].shape==(10,125)
    assert all((np.bincount(g)==25).all() for g in d['blocks'])
    assert (y<3.4).sum()==16 and (d['seconds']>=10).sum()==14
    variants = csv('absolute').iloc[3:]  # The first three entries are reference estimates.
    assert len(variants)==180 and not variants.passes.any()
    assert len(csv('harmonics'))==13
    ref = csv('panel').set_index('name')
    more = csv('channel-summary').set_index('name')
    with np.load(ROOT/'channel-scores.npz') as scores:
        for name in models():
            p = scores[name]
            assert p.shape==(125,10) and np.all((p>=1)&(p<=7))
            for sl,frame in [(slice(0,2),ref),(slice(2,10),more)]:
                z = p[:,sl]
                err = abs(z-y[:,None])
                for subset,mask in [('mae',np.ones(125,bool)),('light',y<3.4),
                                    ('long',d['seconds']>=10),('heavy',y>=4.6)]:
                    np.testing.assert_allclose(frame.at[name,subset],err[mask].mean(),atol=1.e-5)
                assert frame.at[name,'missed']==(z[y<3.4]>=3.4).sum()
                assert frame.at[name,'falseLight']==(z[y>=3.4]<3.4).sum()
        np.testing.assert_allclose(scores['adjusted'][:,:2],d['base'][:,:2],atol=2.e-6)
        with np.load(OUT/'weight0410/heldout.npz') as frozen:
            np.testing.assert_allclose(scores[BASE][:,:2],frozen[BASE][:,:2],atol=1.e-5)
        for k in ('first-0.36','four-0.24','slope-0.36'):
            assert (scores[k]<=scores[BASE]+1.e-8).all()
    assert ref.at['four-0.24','nRecovered']==2
    assert (more.at[BASE,'missed'],more.at['first-0.36','missed'])==(58,47)
    assert (more.at[BASE,'falseLight'],more.at['first-0.36','falseLight'])==(79,93)
    channel = csv('channel-cues')
    assert len(channel)==40 and (channel.available==35).all()
    assert len(csv('partners'))==75
    assert csv('external').hard.max()==0


def tracking():
    t = csv('rule').set_index('name')
    raw = csv('rule-pairs')
    assert len(csv('teacher'))==64 and len(csv('delta'))==60
    assert not csv('teacher').iloc[4:].retain.any() and not csv('delta').retain.any()
    assert (raw.group=='VCTK').sum()==86 and np.isfinite(raw[t.index]).all().all()
    for k in t.index:
        def scores(source,path):
            return raw[(raw.group==source)&(raw.path==path)][k].to_numpy()
        native = scores('VVD','weight-native')
        simulated = scores('VVD','weight-virtual')
        assert len(native)==len(simulated)==12
        assert t.at[k,'native']==(native>0).sum()
        assert t.at[k,'sim']==(simulated>0).sum()
        assert t.at[k,'both']==((native>0)&(simulated>0)).sum()
        assert t.at[k,'tt']==(scores('devices','original')>0).sum()
        np.testing.assert_allclose(t.at[k,'contrast']*t.at[k,'scale'],t.at['tracker','contrast'])
        if k.endswith('-limited'):
            subset = raw[abs(raw.step)>=6]
            np.testing.assert_allclose(subset[k],subset.tracker,atol=1.e-9)
    assert list(t.loc['delta-first-limited',['native','sim','tt','VVDpraat','VVDrubber']])==[10,11,28,4,6]
    assert list(t.loc['delta-first',['native','sim','tt','VVDpraat','VVDrubber']])==[10,11,24,8,8]


if __name__=='__main__':
    verify()
    review()
    panel()
    tracking()
    print('Verified archived and rebalanced choices, 60 images, 125 speakers, 10 conditions and tracking results.')
