"""Protocol and numerical checks for the local five-specialist experiment."""
import unittest
import numpy as np
import pandas as pd
import torch

from data45 import ROOT,TARGETS,BLOCKS,FOCUS,PREV,load,inputs
from net45 import batch
from challenge45 import predict,saved
from prepare45 import CASES


class Verify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2)
        cls.m,cls.x,cls.y,cls.groups = load()

    def test_partitions(self):
        self.assertEqual(self.y.shape,(3764,5))
        np.testing.assert_array_equal(np.isfinite(self.y[::2]).sum(0),[130,516,130,296,940])
        np.testing.assert_array_equal(self.groups[:,::2],self.groups[:,1::2])
        for group in self.groups:
            u = self.m.speaker.to_numpy().repeat(2)
            for k in range(5):
                self.assertFalse(set(u[group==k]) & set(u[group!=k]))

    def test_no_training_leakage_and_export(self):
        x = inputs(self.x,FOCUS['weight'])[:260]
        y = self.y[:260,:1].copy()
        train = (self.groups[0,:260]!=0)[None]
        first = batch(x,y,train,'cpu',(160,64),4510)
        x[~train[0]] += 9999.
        y[~train[0]] = 10.
        second = batch(x,y,train,'cpu',(160,64),4510)
        np.testing.assert_allclose(first[0,train[0]],second[0,train[0]],atol=1.e-6)
        for label in ('solo-weight','focus-size','shared','wide'):
            keys = FOCUS['size'] if label=='focus-size' else BLOCKS
            a = inputs(self.x,keys)[:20]
            with np.load(ROOT/(label+'.npz')) as file:
                z = torch.tensor(((a-file['mean'])/file['scale']).clip(-4,4),dtype=torch.float32)
                for i in [0,2,4]:
                    z = z@torch.tensor(file[f'param{i}'])+torch.tensor(file[f'param{i+1}'])
                    if i<4:
                        z = torch.nn.functional.silu(z)
                expected = z.mean(0).numpy()*file['spread']+file['typ']
            np.testing.assert_allclose(saved(a,label),expected,rtol=1.e-5,atol=1.e-5)

    def test_five_models(self):
        p = predict({k:v[:12] for k,v in self.x.items()})
        self.assertEqual(set(p),{'solo','focus','fixed','shared','wide'})
        for name in ['solo','focus']:
            for key in TARGETS:
                with np.load(ROOT/f'{name}-{key}.npz') as raw:
                    self.assertEqual(raw['param4'].shape[-1],1)
                    self.assertTrue(all(np.isfinite(raw[k]).all() for k in raw.files))
        with np.load(ROOT/'networks.npz') as data:
            for name in data.files:
                z = np.load(ROOT/(name+'-splits.npy'))
                self.assertEqual(z.shape,(10,len(self.y),len(TARGETS)))
                np.testing.assert_allclose(data[name],z.mean(0))

    def test_earlier_estimates(self):
        with np.load(ROOT/'stack.npz') as data,np.load(PREV/'repeated.npz') as before:
            for key in ('043','044'):
                np.testing.assert_allclose(data[key],before[key],atol=1.e-6)
            np.testing.assert_allclose(data['044_blend'],before['blend_reduced'])
        with np.load(ROOT/'balance.npz') as z,np.load(ROOT/'stack.npz') as ref:
            np.testing.assert_allclose(z['base_flat'],ref['044'],atol=1.e-6)

    def test_confidence(self):
        with np.load(ROOT/'confidence.npz') as data:
            self.assertEqual(len(data.files),9)
            for key in data.files:
                q = data[key]
                self.assertEqual(q.shape,(260,3))
                self.assertTrue(np.all(q>=0))
                np.testing.assert_allclose(q.sum(1),1.,atol=1.e-6)
        df = pd.read_csv(ROOT/'confidence-bins.csv')
        self.assertTrue(df.groupby(['method','mic']).n.sum().eq(130).all())
        self.assertTrue((df.right<=df.n).all())

    def test_virtual_and_external(self):
        a = pd.read_csv(ROOT/'stress.csv')
        self.assertEqual(len(a),5*5*(len(CASES)-1))
        f = pd.read_csv(ROOT/'factorial.csv')
        self.assertEqual(len(f),25)
        self.assertTrue((f.cross_up+f.cross_down<=111).all())
        t = pd.read_csv(ROOT/'transfer-pairs.csv')
        self.assertTrue((t.correct<=t.n).all())
        self.assertEqual(set(t[t.group=='large'].n),{522})
        score = pd.read_csv(ROOT/'transfer.csv')
        self.assertEqual(len(score),14)
        self.assertTrue(np.isfinite(score.rho).all())


if __name__=='__main__':
    unittest.main(verbosity=2)
