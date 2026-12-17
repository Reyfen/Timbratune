"""Protocol and leakage checks for the local data, without any playback."""
import unittest
import numpy as np
import pandas as pd
from grid import ROOT, TARGETS, GRID, inputs, folds, population
from classical import masks,pack,classical
from asymmetric import coefficients
from assess import metrics, load_scores, nested
from objectives import partitions
from nets import fit
import torch


class Verify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)
        cls.x,y = inputs('weight')
        cls.y = y.repeat(2)
        cls.z = cls.x[:,:,129].reshape(260,-1).astype(float)

    def test_cells(self):
        self.assertEqual(sum(map(len,GRID.values())),990)
        self.assertEqual(sum(len(x)**2 for x in GRID.values()),214164)
        for key in TARGETS:
            x,y = inputs(key)
            self.assertTrue(np.isfinite(x).all())
            self.assertTrue(np.isfinite(y).all())
            # No duplicates even when the comparison is limited to 20 recordings.
            subset = x[:20].transpose(2,0,1,3).reshape(len(GRID[key]),-1)
            self.assertEqual(len(np.unique(subset.round(5),axis=0)),len(GRID[key]))
            z,_ = inputs(key,True)
            self.assertTrue((z[:,:,:,-1].sum(2)>0).all())

    def test_partitions(self):
        for key in TARGETS:
            group = folds(key).repeat(2)
            who = population(key).speaker.values.repeat(2)
            for a in [masks(group),*(partitions(key,k,3) for k in range(5))]:
                self.assertTrue(np.array_equal(a[:,::2],a[:,1::2]))
                for t in a:
                    self.assertFalse(set(who[t])&set(who[~t]))

    def test_nesting(self):
        group = folds('weight').repeat(2)
        # Feed training masks as predictions. Every packed score must exclude
        # its own speaker. Also check each outer fold separately.
        train = masks(group)
        self.assertEqual(np.nanmax(pack(train,group)),0)
        for k in range(5):
            leak = train[:,group==k].any(1)
            z = pack(np.broadcast_to(leak[:,None],train.shape),group)
            self.assertTrue(np.isnan(z[k+1,group==k]).all())
            self.assertTrue((z[k+1,group!=k]==0).all())
            self.assertTrue((z[0,group==k]==0).all())

    def test_holdout_mutation(self):
        train = masks(folds('weight').repeat(2))[11]
        def predictions(x,y):
            scores = {k:v[train] for k,v in classical(x,y,train).items()}
            scores['crossed'] = coefficients(x,y,train)
            for k,objective in [('ordinal','default'),('residual','rare_pairs'),
                                ('small','uncertainty')]:
                p = fit(x,y,train[None],'weight',k,'cpu',steps=4,objective=objective)
                scores[k] = p[:,:,train]
            return scores
        baseline = predictions(self.z,self.y)
        z,y = self.z.copy(),self.y.copy()
        z[~train] -= 200
        y[~train] += 3
        altered = predictions(z,y)
        for k in baseline:
            np.testing.assert_allclose(altered[k],baseline[k],atol=2.e-6,err_msg=k)

    def test_network_replay(self):
        from crossnet46 import Replay
        from nets import crossfit
        group = folds('weight').repeat(2)
        views = torch.tensor(self.x[:,:,[129,77]].reshape(len(group),2,-1),dtype=torch.float32)
        for kind in ['ordinal','residual','large']:
            cache = Replay(views,group,kind)
            p,_ = crossfit(self.z,self.y,group,'weight',kind,'cpu',inference=cache,steps=2)
            np.testing.assert_allclose(cache.p[:,:,0],p,atol=.0002,equal_nan=True)
            # Compare the other treatment against the original inference API.
            raw,extra = fit(self.z,self.y,masks(group),'weight',kind,'cpu',steps=2,
                            extra=views[:,1].numpy().astype(float))
            np.testing.assert_allclose(cache.p[:,:,1],pack(extra.mean(1),group),atol=.0002,equal_nan=True)

    def test_selection_mutation(self):
        scores = load_scores('weight')
        g = folds('weight')
        y = self.y[::2].copy()
        p1,s1,_,_ = nested(scores,'weight',y,g)
        y[g==0] = 7.
        p2,s2,_,_ = nested(scores,'weight',y,g)
        pd.testing.assert_frame_equal(s1[s1.fold==0],s2[s2.fold==0])
        for k in p1:
            np.testing.assert_array_equal(p1[k][g==0],p2[k][g==0])

    def test_benchmark(self):
        original = np.load(ROOT/'weight-nested.npz')['044']
        row = metrics(original[None],self.y[::2],'weight').iloc[0]
        self.assertEqual(list(row[['o_correct','s_correct','o_rare','s_rare']]),[99,101,1,1])

    def test_avid_alignment(self):
        from avid import locate,envelope
        r = np.random.default_rng(16)
        raw = r.integers(-3000,3001,size=(320000,2),dtype=np.int16)
        raw[30000:90000,1] //= 6
        ref = raw[28653:202240,1].astype(float)/32768
        score,ch,at,_ = locate(ref,raw,[envelope(v) for v in raw.T])
        self.assertGreater(score,.999)
        self.assertEqual((ch,at),(1,28653))


if __name__=='__main__':
    unittest.main()
