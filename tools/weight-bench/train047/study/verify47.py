"""Verify the frozen report, acoustic controls and all local links. No training or network."""
from html.parser import HTMLParser
import json
from shutil import which
import subprocess
import unittest
import numpy as np
from PIL import Image
from matrix46 import load
from cohorts47 import read,S,group,GROUPS,previous
from dense47 import yin,FS
from light_cases46 import frame_pairs,DIST
from split47 import splits


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids,self.links,self.readers,self.selects = [],[],[],[]
        self.points = 0

    def handle_starttag(self,tag,attrs):
        a = dict(attrs)
        if 'id' in a:
            self.ids.append(a['id'])
        if tag=='article':
            self.readers.append(a['id'])
        if tag=='option':
            self.selects.append(a['value'])
        if tag=='circle':
            self.points += 1
        for key in ['href','src']:
            if key in a:
                self.links.append(a[key])


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = read('readers')
        cls.a = cls.d[cls.d.path==0]
        cls.v,cls.models = load()
        cls.page = (S/'index.html').read_text(encoding='utf-8')
        cls.dom = Page()
        cls.dom.feed(cls.page)

    def test_population(self):
        for j,g in self.d.groupby('path'):
            self.assertEqual(list(g.number),list(range(130)))
            np.testing.assert_array_equal(self.v.mean(1),g.ref)
            np.testing.assert_array_equal(np.sort(self.v,axis=1),g.votes.str.split(expand=True).to_numpy(float))
            np.testing.assert_allclose(self.models['0.4.6'][:,j],g.score)
            np.testing.assert_allclose(g.score,(g.acoustic+g.harmonic)/2,atol=.00005)
            np.testing.assert_array_equal(g.cohort,self.a.cohort)
            self.assertEqual([group(g,k).sum() for k in GROUPS],[5,8,25,3,5])
        self.assertEqual(group(self.a,'all_nearby').sum(),29)
        self.assertEqual((self.a.ref<3.4).sum(),18)
        self.assertTrue((self.a.query('ref<3.4').error>0).all())
        self.assertEqual((self.a.query('ref>=4.6').error<0).sum(),32)
        self.assertEqual(set(self.a.query('ref<3.4 and seconds>=10').code),{'R054','R068'})

    def test_disjoint_votes(self):
        for n in [1,2,3]:
            x,y = splits(self.v,n)
            np.testing.assert_allclose((n*x+(4-n)*y)/4,np.broadcast_to(self.a.ref.to_numpy()[:,None],x.shape))
        q = read('split-votes').query('screener==2').set_index('group')
        np.testing.assert_allclose(q.loc[['light','heavy'],'excess_inward'],[.054,.316],atol=.0005)
        self.assertEqual(list(q.loc[['light','heavy'],'people']),[42,63])
        self.assertTrue(q.loc['light','lo']<0<q.loc['heavy','lo'])

    def test_pitch_check(self):
        for hz in [91.,137.,174.,213.,269.,312.]:
            x = np.arange(881)*2*np.pi*hz/FS
            f,d = yin((np.sin(x)+.4*np.sin(2*x)+.1*np.sin(3*x))[None,:])
            self.assertLess(abs(12*np.log2(f[0]/hz)),.035)
            self.assertLess(d[0],.01)

    def test_matches(self):
        for name,n,delta in [('detected',230,-2.15),('nearby',532,.10),('all_nearby',536,.01)]:
            p = read('pairs-missed-'+name)
            self.assertEqual(len(p),n)
            for pair in [['speaker','frame'],['other','other_frame']]:
                self.assertFalse(p.duplicated(pair).any())
            self.assertFalse(set(p.speaker)&set(p.other))
            self.assertTrue((abs(p[['f0','f1','f2','f3','level']].values)<=[1.50001,120,250,350,4.00001]).all())
            self.assertAlmostEqual(p.groupby('speaker').corrected12.median().median(),delta,places=2)
        q = read('balanced')
        np.testing.assert_allclose(q.avg12,q.avg1-q.avg2,atol=.00005)
        for tag,ids in [('five',5),('identical_votes',3),('detected_missed',2)]:
            z = read('examples').query('set==@tag')
            self.assertEqual(z.number.nunique(),ids)
            self.assertLess(z.cost.max(),1000)
            for r in z.itertuples():
                self.assertAlmostEqual(previous(r.number).loc[r.frame].corrected12,r.corrected12,places=4)
        self.assertEqual(sum(read('contrasts').holm<.05),1)

    def test_order(self):
        r = read('cue-ranking').query("metric=='corrected12' and group=='near'")
        for j,stable,n,hits,model in [(0,True,117,110,85),(1,True,117,93,90),
                                        (0,False,522,415,346),(1,False,522,389,374)]:
            q = r[(r.path==j)&(r.stable==stable)].iloc[0]
            self.assertEqual(q.pairs,n)
            self.assertEqual(q.hits,hits)
            self.assertAlmostEqual(q.model*n,model)
            self.assertEqual(q.recover-q.lose,hits-model)
        e = read('effects')
        missed = e[self.a.cohort=='missed']
        self.assertEqual(list(missed[(missed.angles_light_count+missed.rooms_light_count)>0].code),['R102'])
        self.assertEqual((read('estimates').query("path==0 and method=='score' and group=='missed'").light==0).sum(),7)

    def test_reverse_examples(self):
        def good(i):
            v = previous(i)
            return v[v.use].dropna(subset=DIST).reset_index(drop=True)
        for i,count in [(30,0),(71,1)]:
            self.assertEqual(len(frame_pairs(good(i),good(28))[0]),count)
            self.assertLess(self.a.drop_max.iloc[i],self.a.drop_min.iloc[28])
            self.assertTrue((self.models['0.4.6'][i]>self.models['0.4.6'][28]).all())
        r = read('cue-ranking').query("path==0 and group=='near' and stable").set_index('metric')
        self.assertEqual(list(r.loc[['score','acoustic','harmonic','corrected12'],'hits']),[85,78,92,110])
        h = read('cue-votes').query('path==0').set_index('metric')
        self.assertLess(abs(h.rate.corrected12-h.rate.score),.002)

    def test_contact_and_replay(self):
        x = read('external-contact').query("label=='c35' and cue=='lp16' and path=='full'").set_index('subset')
        self.assertEqual(list(x.loc[['large','near','opposite'],'pairs']),[381,107,48])
        self.assertEqual(list(x.loc[['large','near','opposite'],'right']),[309,74,9])
        w = read('local-contact').query("label=='c35' and cue=='adjusted' and method=='pitch_shape' and mic==0 and threshold==.1").set_index('source')
        np.testing.assert_allclose(w.loc[['avid','ptdb'],'gain'],[.003,.097],atol=.0006)
        gap = read('vtr-shift').query("method=='lp16' and gap==7 and low==140 and high==230").iloc[0]
        self.assertEqual(gap.n,516)
        self.assertAlmostEqual(gap.abs_median,1.572,places=3)

    def test_links(self):
        page = self.dom
        self.assertEqual(len(page.ids),len(set(page.ids)))
        self.assertEqual(page.points,260)
        self.assertEqual(page.readers,page.selects)
        self.assertEqual(set(page.readers),set(self.a.query("cohort!='rest'").code))
        self.assertNotIn('@@',self.page)
        self.assertNotIn('six-matrices',self.page)
        for link in set(page.links):
            if link.startswith('#'):
                self.assertIn(link[1:],page.ids)
            elif not link.startswith('https://'):
                file = (S/link).resolve()
                self.assertTrue(file.is_file(),link)
                if file.suffix=='.png':
                    with Image.open(file) as im:
                        im.verify()

    @unittest.skipUnless(which('node'),'Optional picker interaction check requires Node')
    def test_picker(self):
        js = self.page.split('<script>')[1].split('</script>')[0]
        test = 'const ids='+json.dumps(self.dom.readers)+"""
const panels=ids.map(id=>({id,hidden:true}))
let choose, refresh
const selection={addEventListener:(name,f)=>choose=f}
const location={hash:'#groups'}
const document={getElementById:k=>k==='record'?selection:{scrollIntoView:()=>{}},
  querySelectorAll:()=>panels}
const window={addEventListener:(name,f)=>refresh=f}
""" + js + """
function check(id){
  if(panels.filter(p=>!p.hidden).length!==1 || panels.find(p=>p.id===id).hidden || selection.value!==id) throw Error(id)
}
check('R054')
for (const id of ids){
 selection.value=id
 choose()
 location.hash='#'+location.hash
 refresh()
 check(id)
}
"""
        subprocess.run(['node','-'],input=test,text=True,check=True,timeout=15)


if __name__=='__main__':
    unittest.main(verbosity=2)
