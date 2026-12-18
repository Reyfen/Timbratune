"""Fail if scores, experiment coverage, UI claims or the frozen comparison drift."""
from html.parser import HTMLParser
import numpy as np
from freeze import verify
from drift410 import BOTH,CENTER,external,from_disk
from report410 import ROOT,NAMES,REL,GUARD,HALF,csv,cache,read
from protect410 import FIRST,bounded
from relative410 import relative
from transfer410 import data


class Graphics(HTMLParser):
    def __init__(self):
        super().__init__()
        self.points = 0
        self.labels = []
        self.choices = []

    def handle_starttag(self,tag,attrs):
        a = dict(attrs)
        if tag=='circle':
            assert 40<=float(a['cx'])<=328 and 16<=float(a['cy'])<=304
            self.points += 1
        if tag=='figure':
            self.labels.append(a['data-model'])
        if tag=='option':
            self.choices.append(a['value'])
        if tag=='a' and not a['href'].startswith(('https://','#')):
            assert (ROOT/a['href']).is_file()


def test():
    verify()
    d = read('dev')
    dev = cache(ROOT/'heldout.npz')
    np.testing.assert_allclose(dev['adjusted'],d['base'],atol=2.e-6)
    assert (d['y']<3.4).sum()==16
    assert ((d['y']<3.4)&(d['seconds']>=10)).sum()==2
    assert len(csv('screen'))==257 and len(csv('relative'))==55
    assert (ROOT/'selected.txt').read_text(encoding='utf-8')==FIRST
    assert (ROOT/'relative.txt').read_text(encoding='utf-8')=='timing-1_0.5'
    p = np.linspace(1,7,601)
    for delta in [-.5,0,.5]:
        q = bounded(p,delta,.4,0)
        assert np.all(q[p<=3.4]<=p[p<=3.4]) and np.all(abs(q-p)<=.4)
    for t in [dev]+[cache(ROOT/(k+'-scores.npz')) for k in ['ears','psola','vctk','teacher','tt','dsfd','libri']]:
        for k in NAMES:
            assert np.isfinite(t[k]).all() and np.all((t[k]>=1)&(t[k]<=7))
        b = t['adjusted']
        for k in [GUARD,'mic-0.25',HALF,'mic-1']:
            assert np.all(t[k][b<3.4]<=b[b<3.4]+1.e-10)
        for k in [BOTH,CENTER]:
            assert np.all(t[k][b<=4.]<=b[b<=4.]+1.e-10)
    r = csv('protection').set_index(['model','subset'])
    assert r.loc[(BOTH,'rated'),'up']==0 and r.loc[(BOTH,'rated'),'down']==4
    assert r.loc[(GUARD,'missed'),'up']==8 and r.loc[(GUARD,'missed'),'down']==7
    assert r.loc[('unguarded','recognized'),'up']==13
    assert (csv('transfer').of28==0).all()
    assert len(csv('dsfd-missing'))==1 and len(csv('dsfd'))==59
    assert len(csv('deliberate'))==71
    s = csv('stress')
    assert len(s)==3*(12+3+32) and not s.isnull().any().any()
    assert (s[s.path=='control'].st<=2).all()
    for key in REL:
        assert np.isfinite(s[key]).all()
    w = csv('tracking').set_index('model')
    assert list(w.loc['relative',['native','sim','both','clear','tt','dsNative','dsSim']])==[10,11,10,8,29,3,11]
    assert list(w.loc['adjusted',['native','sim','both','clear','tt','dsNative','dsSim']])==[10,8,8,8,29,3,8]
    a = data('dsfd')
    np.testing.assert_allclose(external(a,from_disk())[BOTH],cache(ROOT/'dsfd-scores.npz')[BOTH])
    def pair(i,j):
        return np.diff(relative({k:a[k][[i,j]] for k in ['phase','base','x']})['timing-1_0.5']).item()
    assert pair(0,0)==0
    np.testing.assert_allclose(pair(0,15),-pair(15,0),atol=1.e-10)
    long = data('long')
    assert len(long['people'])==50 and len(long['seconds'])==400 and long['seconds'].min()>22
    check = Graphics()
    check.feed((ROOT/'index.html').read_text(encoding='utf-8'))
    assert check.choices==list(NAMES) and check.labels==[k for k in NAMES for i in range(2)]
    assert check.points==2*125*len(NAMES)
    print('Verified frozen scores, light protection, paired changes, controls, counts, plots and links.')


if __name__=='__main__':
    test()
