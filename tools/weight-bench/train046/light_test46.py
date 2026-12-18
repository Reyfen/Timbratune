"""Recheck local report claims, holdouts, paired measurements and range fitting."""
from html.parser import HTMLParser
from itertools import combinations
from unittest import TestCase,main
from PIL import Image
import numpy as np
import pandas as pd
from matrix46 import CUT,LEGACY,DEST,load,categories,matrices
from light_report46 import read
from light_bounds46 import learn,nested,clusters,alpha,classify,CURRENT
from light_cases46 import DIST,CALIPER


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls,self.ids,self.images = [],[],[]

    def handle_starttag(self,tag,attrs):
        props = dict(attrs)
        if 'id' in props:
            self.ids.append(props['id'])
        if tag=='img':
            self.images.append(props['src'])
        if tag=='a':
            self.urls.append(props['href'])


class LightStudy(TestCase):
    def test_six_tables(self):
        summary,all_rows = matrices()
        self.assertEqual(len(all_rows),150)
        for key,df in all_rows.groupby(['model','path']):
            self.assertEqual(len(df),25)
            self.assertEqual(df['count'].sum()+df.invalid.iloc[::5].sum(),130)
            for _,r in df.groupby('reference'):
                self.assertAlmostEqual(r.percent.sum(),100)
                self.assertAlmostEqual(r.percent_all.sum()+100*r.invalid.iloc[0]/r.n.iloc[0],100)
        self.assertEqual(summary.right.tolist(),[35,85,83,36,87,87])
        # A CSV does not preserve the platform-specific integer width of numpy counts.
        counts = ['n','valid','invalid','count']
        normalized = all_rows.astype({key:'int64' for key in counts})
        pd.testing.assert_frame_equal(normalized,read('six-matrices'),atol=1.e-6,rtol=0)
        np.testing.assert_array_equal(categories(CUT),[3,2,1,0])
        np.testing.assert_array_equal(categories(np.r_[LEGACY,-1,20,np.nan],'0.3.2'),[3,2,1,0,-1,-1,-1])

    def test_groups_and_votes(self):
        votes,scores = load()
        self.assertAlmostEqual(alpha(votes),.41339306,places=6)
        self.assertAlmostEqual(alpha((votes<=3).astype(float)),.1555848,places=6)
        a = read('readings').query('path==0')
        self.assertEqual(a[['hit','miss','near','near_medium','false']].sum().tolist(),[7,11,29,25,3])
        self.assertEqual(((a.acoustic>=3.4)&(a.harmonic>=3.4)&a.miss).sum(),8)
        self.assertEqual(a[a.miss].stable_light.sum(),7)
        self.assertEqual(((a.ref<3.4)&(a.seconds>=10)).sum(),2)
        light = a.ref<3.4
        np.testing.assert_allclose(a[light].prior,a[light].score,atol=1.e-6)
        self.assertEqual((np.diff(scores[CURRENT][light]<3.4,axis=1)!=0).sum(),2)

    def test_frame_matches(self):
        for label,n in [('hit',346),('near',680),('near_medium',676)]:
            v = read('frames-miss-'+label)
            self.assertEqual(len(v),n)
            for prefix in ['','ref_']:
                self.assertFalse(v.duplicated([prefix+'speaker',prefix+'frame']).any())
            self.assertFalse(set(v.speaker)&set(v.ref_speaker))
            self.assertTrue((abs(v[DIST])<=CALIPER+1.e-6).all().all())
            self.assertAlmostEqual(v.groupby('speaker').corrected12.median().median(),
                                   {'hit':-2.806,'near':.063,'near_medium':.075}[label],places=3)

    def test_opposed(self):
        d = read('against-pitch').query('path==0')
        q = d.query("subset=='lower_larger'").set_index('method')
        self.assertEqual(q.loc['score',['n','left','right','correct']].tolist(),[118,14,21,17])
        self.assertEqual(q.loc['corrected12','correct'],84)
        for _,g in d.groupby('method'):
            counts = g.set_index('subset')['correct']
            self.assertEqual(counts['all'],counts[['higher','similar','lower']].sum())

    def test_controls(self):
        a = read('interventions').query("model=='hard' and subset=='all'").set_index('condition')
        self.assertEqual(len(a),9)
        self.assertTrue((a.n==130).all())
        self.assertEqual(a.loc['pitch_down',['heavier','left_light']].tolist(),[121,10])
        self.assertEqual(a.loc['fixed160','light'],0)
        self.assertAlmostEqual(a.loc['gain_down','mean_abs'],.011,places=3)

    def test_ordered_optimizer(self):
        rng = np.random.default_rng(42)
        for _ in range(6):
            x = rng.integers(10,25,size=14)/4
            y = np.r_[np.arange(5),rng.integers(0,5,size=9)]
            z = np.unique(x)
            grid = np.unique(np.r_[CUT,(z[1:]+z[:-1])*.5])
            options = np.array(list(combinations(grid,4)))
            for method in ['five','balanced']:
                weight = 1/np.bincount(y)[y] if method=='balanced' else np.ones(len(y))
                loss = lambda c:((classify(x,c[:,None,:])!=y)*weight).sum(1)
                opt = learn(x,y,CUT,method)
                self.assertAlmostEqual(loss(opt[None])[0],loss(options).min())
                self.assertTrue((np.diff(opt)>0).all())

    def test_fold_provenance(self):
        y = load()[0].mean(1)
        data = read('boundaries')
        for r in range(10):
            g,raw = nested(r)
            for k in range(5):
                tr = g!=k
                self.assertFalse(np.intersect1d(np.where(tr)[0],np.where(~tr)[0]).size)
                part = data[(data.rep==r)&(data.fold==k)]
                v = part[part.model=='votes'].iloc[0,4:].to_numpy(float)
                np.testing.assert_allclose(v,clusters(y[tr]))
                v = part[(part.model==CURRENT)&(part.method=='five')].iloc[0,4:].to_numpy(float)
                values = raw[CURRENT][k+1,tr].ravel()
                np.testing.assert_allclose(v,learn(values,classify(y[tr],CUT).repeat(2),CUT,'five'))

    def test_rules(self):
        d = read('decisions').query("rep==-1 and model=='0.4.6'")
        self.assertEqual(d[d.method=='five'].exact.tolist(),[81,88])
        self.assertEqual(d[d.method=='balanced'].false_light.tolist(),[33,30])
        self.assertEqual(read('redefined-labels').query('rep==-1').changed.tolist(),[46,46])
        c = read('corrections').query("rep==-1 and method=='local_contrast'")
        self.assertEqual(c.exact.tolist(),[85,89])
        self.assertEqual(c.false_light.tolist(),[1,0])
        t = read('light-detector')
        x = t[(t.method=='both')&(t['mode']=='replace')&(t.threshold<.5)]
        self.assertEqual(x.light.tolist(),[9,10])
        self.assertEqual(x.false_light.tolist(),[6,4])

    def test_report(self):
        for name in ['index','six-matrices']:
            doc = (DEST/(name+'.html')).read_text(encoding='utf-8')
            parser = Links()
            parser.feed(doc)
            self.assertEqual(len(parser.ids),len(set(parser.ids)))
            if name=='index':
                self.assertEqual(len(parser.images),49)
                self.assertEqual(doc.count('<option '),48)
                self.assertEqual(doc.count('<svg '),6)
            else:
                self.assertEqual(doc.count('<table>'),6)
                self.assertEqual(doc.count('<td '),150)
            self.assertNotRegex(doc,r'@[a-z]+@')
            for link in parser.urls:
                if link.startswith('#'):
                    self.assertIn(link[1:],parser.ids)
                elif not link.startswith('https://'):
                    self.assertTrue((DEST/link).is_file(),link)
            for path in parser.images:
                with Image.open(DEST/path) as img:
                    self.assertEqual(img.size,(1490,1120) if path=='triplet.png' else (1360,514))
                    img.verify()


if __name__=='__main__':
    main()
