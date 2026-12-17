"""Small protocol tests with the private corpus. Invoke with the kit Python."""
from pathlib import Path
import sys
import unittest

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import anchors
from direction import supported
import heldout
import learn
import sequence
import readout


class ProtocolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(2)
        cls.d = learn.read(learn.CORPUS)

    def test_fold_groups_and_paths(self):
        for k in range(5):
            for r in range(1, 5):
                tr, va, test = learn.partitions(self.d, k, rotate=r)
                self.assertEqual(len(set(tr) | set(va) | set(test)), 556)
                self.assertEqual((test >= 524).sum(), 32)
                for ids in (tr, va):
                    self.assertTrue((ids < 524).all())
                    self.assertTrue(np.all(ids[1::2] == ids[::2]+1))
                    self.assertFalse(set(self.d['person'][ids]) & set(self.d['person'][test]))

    def test_no_title_overlap(self):
        for a in range(1, 7):
            for b in range(a+1, 7):
                visits = []
                for k in range(5):
                    tr, va, test = heldout.select_records(self.d, a, b, k)
                    self.assertFalse(np.isin(self.d['take'][np.r_[tr, va]], [a,b]).any())
                    visits.extend(self.d['person'][test[::4]].tolist())
                self.assertEqual(sorted(visits), list(range(22)))

    def test_heldout_data_cannot_change_training(self):
        tr, va, test = learn.partitions(self.d, 0)
        x = self.d['cam'].copy()
        z1, _ = learn.normalize(x, tr)
        x[np.r_[va, test]] = 100000.
        z2, _ = learn.normalize(x, tr)
        np.testing.assert_array_equal(z1[tr], z2[tr])
        targets, _ = learn.targets(self.d, tr, 'cpu')
        self.assertAlmostEqual(float(targets[1].sum()), 1., places=5)
        self.assertTrue(np.all(self.d['source'][tr[targets[3].numpy()]] == 0))

    def test_reversing_comparison_negates_the_score(self):
        m = anchors.Comparator(6).eval()
        z = m(torch.randn(4, 6))
        self.assertTrue(torch.allclose(z, -z.T, atol=1e-6))

    def test_constant_target_and_hidden_rows(self):
        x = np.random.default_rng(42).standard_normal((12, 4))
        tr = np.arange(4)
        scores = readout.solve(x @ x.T, tr, np.full(4, .45), np.ones(4, bool), 1., 1.)
        np.testing.assert_allclose(scores[:, 0], .45)
        # Replacing a different test speaker cannot affect a held-out prediction.
        x[-1] *= 10000
        again = readout.solve(x @ x.T, tr, np.full(4, .45), np.ones(4, bool), 1., 1.)
        np.testing.assert_allclose(scores[0], again[0])

    def test_tentative_directions(self):
        h = np.array([.3, .1, .2, .4, -.4, .4, 0., np.nan])
        n = np.array([.3, .1, .2, .1, .3, .4, .6, .3])
        c = np.array([.2, .2, .1, .09, .3, -.3, .5, .2])
        expected = [True, False, True, False, False, False, False, False]
        np.testing.assert_array_equal(supported(h, n, c), expected)
        np.testing.assert_array_equal(supported(-h, -n, -c), expected)
        self.assertFalse(supported(.4, .3, float('nan')))

    def test_temporal_padding(self):
        mask = torch.ones(3, 96, 1)
        mask[-1, 11:] = 0.
        parent = torch.tensor([0, 0, 1])
        extra = torch.randn(2, 214)
        x = torch.randn(3, 96, 80)
        for name in sequence.TRIALS:
            model = sequence.Encoder(name, 214).eval()
            with torch.no_grad():
                a = model(x, mask, parent, extra)
                b = model(x + (1.-mask)*50, mask, parent, extra)
            self.assertTrue(torch.isfinite(a).all())
            self.assertTrue(torch.allclose(a, b, atol=1.e-6), name)


if __name__ == '__main__':
    unittest.main()
