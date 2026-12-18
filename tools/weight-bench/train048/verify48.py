"""Verify independent speaker sets, output reconstruction, reader controls and local replay."""
from itertools import combinations
from argparse import ArgumentParser
import re
import numpy as np
import pandas as pd
from panel47 import plan, REMOVED, KEEP, REPLAY, ALL, IX, inputs, R, K
from stack48 import saved, gather, BLOCK, TRIPLES, NAMES
from cross47 import scores
from gates48 import GRADE, predict
from assess48 import read
from train48 import rows,at
from inner48 import DIR
from replay47 import Replay


def split_checks(a,z):
    rt = read('routes')
    assert np.array_equal(rt['blocks'],plan())
    assert not rt['fit'][:,:,REMOVED].any()
    assert np.all(rt['rt'][:,:,REMOVED]==-1)
    for r,g in enumerate(plan()):
        for j,tri in enumerate(TRIPLES):
            mask = np.isin(g,tri)
            assert np.array_equal(rt['fit'][r,j],(g>=0)&~mask)
            assert np.array_equal((rt['rt'][r,j]>=0).all(-1),mask)
            assert mask.sum()==75 and rt['fit'][r,j].sum()==50
    parts = saved()
    for r in range(R):
        for j,(k,l) in enumerate(combinations(range(K),2)):
            ix,n,m,g = gather(parts,r,k,l)
            assert set(BLOCK[r,ix]).isdisjoint({k,l})
            for t,mode in enumerate(['light-net','equal']):
                risk = scores(n,m,g,mode,a['y'][ix].repeat(2))
                assert np.array_equal(np.unravel_index(risk.argmin(),risk.shape),a['choices'][r,j,t])
    assert np.array_equal(a['keep'],KEEP)
    assert np.array_equal(a['blocks'],BLOCK)
    assert (np.isfinite(a['inner'])==(BLOCK[:,None,:]!=np.arange(5)[None,:,None])[:,:,:,None,None]).all()
    for b,tr in enumerate(z['train']):
        r,k = divmod(b,K)
        assert np.array_equal(tr,KEEP[BLOCK[r]!=k]) and not np.isin(tr,REMOVED).any()
    print('100 innermost splits, 200 pair decisions and 50 selector holdouts verified.')


def replay_checks(a,z,private):
    base = inputs(True)
    agents = read('gate-folds')
    np.testing.assert_array_equal(agents.pop('train'),z['train'])
    for b in range(R*K):
        r,k = divmod(b,K)
        use = BLOCK[r]==k
        tr = KEEP[~use]
        features = rows(base,a['inner'][r,k,~use],IX[tr,:2],base['seconds'][tr,None])
        state = at(agents,b)
        np.testing.assert_allclose(state['mu'],features.mean((0,1)))
        np.testing.assert_allclose(state['sd'],features.std((0,1)).clip(.02))
        test = KEEP[use]
        x = rows(base,a['outer'][r,use],ALL[test],base['seconds'][test,None])
        p,w = predict(x.reshape(-1,25),state)
        assert list(p)==list(z['methods'])
        np.testing.assert_allclose(np.stack(list(p.values())).reshape(len(p),25,52),
                                   z['outer'][:,r][:,use],atol=1.e-6)
        np.testing.assert_allclose(np.stack(list(w.values())).reshape(len(p),25,52,3),
                                   z['weights'][:,r][:,use],atol=1.e-6)
    engine = Replay(*(base[key][REPLAY] for key in ['a','h','s']))
    np.testing.assert_allclose(np.stack([engine.predict(key) for key in NAMES],axis=-1),a['replay'],atol=5.e-6)
    saved = read('gate')
    expected = dict(external=344,ears=370,bookends=222)
    if private:
        expected.update(local=32,windows=96,matched=160)
        for j in range(8):
            row = read('windows/'+str(j))
            assert row['quality'].min()>.4 and np.diff(row['starts']).min()>=441000
    for name,length in expected.items():
        raw = read(name)
        assert raw['context'].shape==(length,25)
        p,w = predict(raw['context'],saved)
        assert list(p)==list(raw['methods'])==list(z['methods'])
        np.testing.assert_allclose(np.stack(list(p.values())),raw['scores'],atol=1.e-6)
        np.testing.assert_allclose(np.stack(list(w.values())),raw['weights'],atol=1.e-6)
        # One file alone must get the same answer as the same file within a speech collection.
        q,_ = predict(raw['context'][:1],saved)
        np.testing.assert_allclose(np.stack(list(q.values()))[:,0],raw['scores'][:,0],atol=1.e-6)
    print(len(z['methods']),'methods replayed across every outer fold plus',sum(expected.values()),'external inputs.')


def check(private):
    a,z = read('stack'),read('scores')
    split_checks(a,z)
    replay_checks(a,z,private)
    p = z['outer'].mean(1,dtype=float)
    y = a['y'][:,None]
    df = pd.read_csv(DIR/'metrics.csv').set_index('id')
    assert list(df.index)==list(z['methods'])
    np.testing.assert_allclose(abs(p[:,:,:2]-y).mean((1,2)),df.mae)
    np.testing.assert_allclose(p[3],p[:3].mean(0),atol=1.e-6)
    np.testing.assert_array_equal((abs(p[:,:,:2]-y)>1).sum((1,2)),df.big)
    assert np.isfinite(p).all() and (p>=1).all() and (p<=7).all()
    report = (DIR/'index.html').read_text(encoding='utf-8')
    for href in re.findall(r'href="([^"]+)"',report):
        assert (DIR/href).is_file()
    assert 'NaN' not in report and '<script src' not in report
    assert report.count('<circle ')==125*2
    print('Verified score aggregation, local links and 250 plotted readings.')


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('--private',action='store_true')
    check(parser.parse_args().private)
