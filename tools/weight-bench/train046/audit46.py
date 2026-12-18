"""Audit completeness and consistency of aggregate outputs from the full local run."""
from html.parser import HTMLParser
import unittest
import numpy as np
import pandas as pd
from grid import ROOT,GRID,TARGETS,BANDS,population
from assess import FAMILIES
from pipeline46 import STAGES,HERE
from ranges import margins,quantile


def table(name):
    return pd.read_csv(ROOT/(name+'.csv'))


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.tabs = []
        self.targets = []
        self.links = []
        self.content = []
        self.active = []

    def handle_starttag(self,tag,attributes):
        values = dict(attributes)
        if 'id' in values:
            self.ids.append(values['id'])
        if tag=='input':
            self.tabs.append(values['id'])
        if tag=='label':
            self.targets.append(values['for'])
        if tag=='a':
            self.links.append(values['href'])
        if tag in ['script','iframe','video','audio','embed'] or 'src' in values:
            self.active.append(tag)

    def handle_data(self,data):
        self.content.append(data)


class Audit(unittest.TestCase):
    def test_grid(self):
        screen = table('comparisons-8910')
        self.assertEqual(len(screen),8910)
        self.assertFalse(screen.duplicated(['target','config','method']).any())
        crossed = table('preprocessing-214164')
        self.assertEqual(len(crossed),214164)
        self.assertFalse(crossed.duplicated(['target','train_config','test_config']).any())
        self.assertEqual(crossed.matched.sum(),990)
        self.assertTrue(np.isfinite(crossed[['original_mae','simulated_mae']]).all().all())
        total = 0
        for key in TARGETS:
            rows = table(key+'-screen')
            self.assertEqual(len(rows),9*len(GRID[key]))
            self.assertEqual(set(rows.method),set(FAMILIES))
            self.assertFalse(rows.duplicated(['method','config']).any())
            self.assertTrue(np.isfinite(rows[['o_mae','s_mae','o_rho','s_rho']]).all().all())
            self.assertEqual(table(key+'-shortlist').groupby('fold').config.nunique().tolist(),[25]*5)
            self.assertEqual(len(table(key+'-objectives')),9 if key=='weight' else 6)
            for row in table(key+'-shortlist').itertuples():
                with np.load(ROOT/f'objectives/{key}/{row.fold}-{row.config}.npz') as raw:
                    self.assertTrue(all(raw[k].shape[0]==10 and np.isfinite(raw[k]).all() for k in raw.files))
            with np.load(ROOT/f'asymmetric/{key}.npz') as raw:
                n = len(GRID[key])
                self.assertEqual(raw['costs'].shape,(5,n,n))
                self.assertTrue(np.isfinite(raw['costs']).all())
                total += n*n
        self.assertEqual(total,214164)
        self.assertEqual(len(table('negative-control')),101)

    def test_contour(self):
        v = table('contour')
        self.assertEqual(len(v),6480)
        self.assertFalse(v.duplicated(['method','i','view']).any())
        self.assertEqual(len(table('sets')),11)
        self.assertEqual(len(table('augment-choices')),2500)
        self.assertEqual(len(table('resynthesis')),25)

    def test_crossnet(self):
        from nets import NAMES
        total = 0
        for key in TARGETS:
            path = ROOT/(key+'-crossnet-screen.csv')
            measures = ['o_rho','s_rho','o_mae','s_mae']
            cols = ['method','train_config','test_config']
            data = pd.read_csv(path,usecols=cols+measures)
            self.assertTrue(np.isfinite(data[measures]).all().all())
            n = len(GRID[key])
            self.assertEqual(len(data),5*n*n)
            self.assertFalse(data.duplicated(cols).any())
            self.assertEqual(set(data.method),set(NAMES))
            for name in cols[1:]:
                self.assertEqual(set(data[name]),set(range(n)))
            diagonal = data[data.train_config==data.test_config].rename(columns={'test_config':'config'})
            original = table(key+'-screen')
            original = original[original.method.isin(NAMES)]
            sort = ['method','config']
            np.testing.assert_allclose(diagonal.sort_values(sort)[measures],original.sort_values(sort)[measures],
                                       atol=.000002,rtol=.000002)
            self.assertEqual(len(table(key+'-crossnet-choices')),5*2*6*25)
            with np.load(ROOT/f'{key}-crossnet.npz') as replay,np.load(ROOT/f'{key}-nested.npz') as old:
                self.assertEqual(len(replay.files),24)
                for method in NAMES:
                    np.testing.assert_allclose(replay[method+'_matched_1'],old[method],atol=.00005)
            total += len(data)
        self.assertEqual(total,1070820)

    def test_temporal(self):
        from temporal import ARCHS,WINDOWS
        ts = table('temporal')
        self.assertEqual(len(list((ROOT/'temporal').glob('*.npz'))),180)
        self.assertEqual(set(ts.method),set(ARCHS))
        self.assertEqual(set(ts.test_bins),set(WINDOWS))
        self.assertEqual(len(ts),480)
        self.assertEqual(len(ts[ts.target=='weight']),320)
        self.assertFalse(ts.duplicated(['target','method','trained_bins','test_bins']).any())
        self.assertTrue(np.isfinite(ts[['o_mae','s_mae']]).all().all())

    def test_references(self):
        with np.load(ROOT/'weight-nested.npz') as raw:
            pred = np.digitize(raw['044'],BANDS)
        truth = np.digitize(population('weight').weight,BANDS)[:,None]
        np.testing.assert_equal((pred==truth).sum(0),[99,101])
        micro = table('channels').set_index(['model','condition'])
        for key,expected in [('032',[50,50]),('040',[46,45]),('prior',[98,101])]:
            self.assertEqual([micro.loc[(key,c),'correct'] for c in ['original','medium']],expected)
        for key in ['rooms','measured']:
            with np.load(ROOT/f'{key if key=="measured" else "room"}-scores.npz') as raw:
                for method in ['prior','band','room','mixed','hard','soft']:
                    self.assertEqual(raw[method].shape,(130,15))
                    self.assertTrue(np.isfinite(raw[method]).all())
        self.assertEqual(len(table('duration')),30)
        self.assertEqual(len(table('calibration')),21)
        self.assertEqual(len(table('mixed').query("factor=='paired_channel'")),4)
        self.assertTrue(table('mixed').query("factor=='paired_channel'").n.eq(740).all())

    def test_rooms(self):
        from rooms import assignment
        ids = assignment()
        self.assertEqual(len(set(ids.ravel())),260)
        for r in range(10):
            g = np.load(ROOT/f'fusion/{r}.npz')['group'][::2]
            for k in range(5):
                self.assertFalse(set(ids[g==k].ravel())&set(ids[g!=k].ravel()))
        for key in ['room','measured']:
            for row in table(key+'-intervals').itertuples():
                self.assertEqual(row.n,260)
                self.assertEqual(row.correct-row.reference,row.improved-row.worse)
                self.assertTrue(row.lo<=row.advantage<=row.hi)

    def test_reserved_responses(self):
        from unseen_rooms import reserved,TEST
        self.assertEqual(len(reserved()),10)
        sub = table('unseen-rooms')
        sub = sub[sub.condition.isin(TEST)]
        counts = sub.groupby('model').correct.sum()
        gain = table('unseen-interval').iloc[0]
        self.assertEqual(gain.improved-gain.worse,counts.hard-counts.prior)
        self.assertAlmostEqual(gain.gain,(counts.hard-counts.prior)/1300)
        self.assertTrue(gain.lo<=gain.gain<=gain.hi)
        with np.load(ROOT/'unseen-scores.npz') as raw,np.load(ROOT/'branches-scores.npz') as trial:
            for name in ['prior','hard']:
                self.assertEqual(raw[name].shape,(130,25))
                np.testing.assert_allclose(raw[name],trial[name],atol=.00005)
                self.assertTrue(np.isfinite(raw[name]).all())

    def test_angles(self):
        from angles46 import TEST,selection
        devices = selection()
        self.assertEqual(devices.shape,(130,2))
        self.assertTrue((devices[:,0]!=devices[:,1]).all())
        df = table('angle-rooms')
        self.assertTrue(df[df.condition.isin(TEST)].groupby('model').size().eq(18).all())
        with np.load(ROOT/'angle-scores.npz') as raw,np.load(ROOT/'branches-scores.npz') as prior:
            for name in ['prior','hard','guarded']:
                self.assertEqual(raw[name].shape,(130,33))
                self.assertTrue(np.isfinite(raw[name]).all())
                np.testing.assert_allclose(raw[name][:,:15],prior[name][:,:15],atol=.00005)
        with np.load(ROOT/'restore-scores.npz') as raw:
            self.assertEqual(len(raw.files),21)
            for name in raw.files:
                self.assertEqual(raw[name].shape,(130,43))
                self.assertTrue(np.isfinite(raw[name]).all())
            np.testing.assert_allclose(raw['unchanged'],raw['prior'],atol=.00005)
        self.assertEqual(len(table('restore-summary')),126)

    def test_export(self):
        from frozen46 import FILE,ARMS,infer
        with np.load(FILE,allow_pickle=False) as raw:
            for k in raw.files:
                self.assertIn(raw[k].dtype.kind,'fiu')
                self.assertTrue(np.isfinite(raw[k]).all())
        with np.load(ROOT/'channels/0.npz') as sample:
            scores = infer(sample['x'],sample['reduced'])
        self.assertTrue(np.isfinite(scores['selected']).all())
        choices = np.stack([scores[name] for name in ARMS])
        np.testing.assert_allclose(scores['selected'],choices[scores['index'],np.arange(choices.shape[1])])
        switches = table('switch')
        self.assertEqual(len(switches),12)
        self.assertTrue(switches.n.eq(324).all())
        self.assertTrue(switches.large.eq(76).all())

    def test_light_detection(self):
        trial = table('binary')
        self.assertEqual(len(table('binary-auc')),48)
        self.assertEqual(len(trial),18)
        self.assertTrue((trial.opposite<=trial.false_light).all())
        old = table('light')
        self.assertEqual(len(old),100)
        base = old.query("source=='refit_members' and method=='mean'")
        for field in ['correct','light','false_light','long','rare']:
            self.assertEqual(trial.query("method=='prior'")[field].tolist(),base[field].tolist())
        for _,rows in old.groupby(['source','mic']):
            votes = rows.set_index('method')
            self.assertGreaterEqual(votes.loc['light_1','light'],votes.loc['light_5','light'])
            self.assertGreaterEqual(votes.loc['light_5','light'],votes.loc['mean','light'])

    def test_vowels(self):
        for name in ['vowels','air-singers']:
            data = table(name)
            self.assertFalse(data.duplicated(['method','path','subset']).any())
            self.assertTrue(data.groupby('method').size().eq(12).all())
            self.assertTrue(data[data.subset=='same'].n.eq(200).all())
            self.assertTrue(data[data.subset=='different'].n.eq(800).all())
            np.testing.assert_equal((data.correct-data.reference).values,(data.improved-data.worse).values)
        v = table('vowels').query("method=='ridge' and subset=='same'").set_index('path')
        vs = table('vocalset').query("target=='breath' and method=='ridge'").sort_values('mic')
        self.assertEqual(v.loc[['original','medium'],'correct'].tolist(),vs.positive.tolist())

    def test_confidence(self):
        self.assertEqual(quantile(np.arange(26),.90),24)
        self.assertTrue(np.isinf(quantile(np.arange(8,dtype=float),.95)))
        np.testing.assert_allclose(margins(np.array([4.,4.,4.]),np.arange(3)),[.6,0.,.6])
        q = table('intervals')
        self.assertTrue(q.n.eq(130).all())
        self.assertTrue((q.single_right<=q.single).all())
        self.assertTrue((q.simultaneous<=q.covered).all())
        self.assertTrue(table('confidence-groups').n.eq(26).all())
        for name,g in q.groupby(['rep','mic','scale','channel','target']):
            self.assertTrue(g.sort_values('level').covered.is_monotonic_increasing,name)

    def test_new_confidence(self):
        from certainty46 import DEV,DESIGNS,CONDITIONS
        from consensus46 import groups,votes
        truth,prob,subsets = groups(votes())
        self.assertTrue((subsets['stable']^subsets['fragile']).all())
        np.testing.assert_allclose(prob.sum(1),1)
        for rep in range(10):
            with np.load(ROOT/f'certainty/{rep}.npz') as raw:
                z,group = raw['values'],raw['group']
                for k in range(5):
                    self.assertTrue(np.isnan(z[k+1,group==k]).all())
                    self.assertTrue(np.isfinite(z[k+1,group!=k][:,DEV]).all())
                    self.assertTrue(np.isnan(z[k+1,:,15:]).all())
        bins = table('certainty-groups')
        self.assertTrue((bins.people<=bins.n).all())
        self.assertTrue((bins.people<=130).all())
        self.assertTrue(((0<=bins.lo)&(bins.lo<=bins.hi)&(bins.hi<=1)).all())
        with np.load(ROOT/'certainty.npz') as raw,np.load(ROOT/'unseen-scores.npz') as ref:
            np.testing.assert_allclose(raw['score'],ref['hard'],atol=.00005)
            hit = np.digitize(raw['score'],BANDS)==truth[:,None]
            for name in DESIGNS:
                np.testing.assert_allclose(raw[name].sum(2),1)
                for key,cols in CONDITIONS.items():
                    sel = bins[(bins.method==name)&(bins.condition==key)]
                    self.assertEqual(sel.n.sum(),130*len(cols))
                    self.assertEqual(sel.correct.sum(),hit[:,cols].sum())

    def test_contact_and_transfer(self):
        av = table('avid-coverage')
        self.assertEqual((len(av),av.who.nunique()),(795,50))
        self.assertTrue((av.match>=.92).all() and (av.support>=30).all())
        self.assertTrue((av.seconds>10).all())
        rows = table('contactnet-rows')
        self.assertFalse(rows.query("corpus=='libri'").development.any())
        self.assertEqual(rows.groupby(['corpus','person']).development.nunique().max(),1)
        self.assertEqual(rows.query('development').person.nunique(),42)
        self.assertTrue(rows.groupby('key').mic.nunique().eq(2).all())
        self.assertEqual(len(list((ROOT/'contact-models').glob('*.npz'))),72)
        self.assertEqual(len(table('contactnet')),96)
        self.assertEqual(len(table('contactnet-weight')),53)
        self.assertEqual(len(table('contactnet-direction')),192)
        self.assertTrue(table('vocalset').n.eq(200).all())
        self.assertTrue(table('teacher-audit').query("subset=='all'").n.eq(12).all())
        for row in table('direction-songs').itertuples():
            self.assertEqual(row.issued,row.correct+row.wrong)
            self.assertLessEqual(row.large_wrong,row.wrong)
            self.assertLessEqual(row.issued,324)

    def test_offline_report(self):
        for commands in STAGES.values():
            for cmd in commands:
                self.assertTrue((HERE/(cmd.split()[0]+'.py')).is_file())
        page = Page()
        page.feed((ROOT/'report.html').read_text(encoding='utf-8'))
        self.assertEqual(len(set(page.ids)),len(page.ids))
        self.assertEqual(page.tabs,page.targets)
        self.assertGreaterEqual(len(page.tabs),8)
        self.assertFalse(page.active)
        for href in page.links:
            if href.startswith('#'):
                self.assertIn(href[1:],page.ids)
            else:
                self.assertTrue((ROOT/href).is_file(),href)
        self.assertNotIn('nan',' '.join(page.content).lower().split())


if __name__=='__main__':
    unittest.main()
