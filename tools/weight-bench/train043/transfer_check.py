"""Test speech-trained counterexamples on untouched singing and virtual controls."""
import sys
from pathlib import Path
import numpy as np
from direction import supported

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent / 'obj/weight043'


def pack():
    import learn
    d = learn.read(learn.CORPUS)
    x = learn.tabular(learn.summaries(d), 'balanced')
    with np.load(ROOT / 'matrix.npz') as data:
        assert np.allclose(x[264:], data['x'][:, :374])
    np.save(ROOT / 'song-acoustics.npy', x[:264])


def solve_speech():
    import evaluate as ev
    from matched_speech import contrasts
    from readout import kernels, solve
    d = ev.corpus()
    with np.load(ROOT / 'matrix.npz') as data:
        x = data['x'][:, :374].astype(float)
        f0 = data['f0'][:, :, :374].reshape(390, -1).astype(float)
        stress = data['stress'][:, :374].astype(float)
    songs = np.load(ROOT / 'song-acoustics.npy')
    train = np.arange(260)
    y = d['y'][264:524].astype(float)
    long = d['seconds'][264:524]>=10
    gram = kernels(np.vstack([x[:260], f0, songs, x[260:], stress]), len(train), acoustic_only=True)['acoustic']
    for mode in ('standard', 'matched', 'conflict'):
        loss = contrasts(12*x[:260:2, 0], y[::2], mode)
        out = solve(gram, train, y, long, 0. if mode=='standard' else .5, 1., loss)[:, 0]
        yield mode, out[:264], out[264:296], out[296:]


def variants(hybrid, network, support, speech):
    a = .5*(hybrid+network)
    base = (abs(a)>=.2) & (hybrid*network>0)
    guard = supported(hybrid,network,support)
    return dict(raw=a, speech=speech, guard=np.where(guard,a,0.),
                replace=np.where(base & (np.sign(a)*speech >= .1), a, 0.),
                extra=np.where(guard & (np.sign(a)*speech > 0), a, 0.),
                vote=np.where((abs(a)>=.2) & (a*speech>0),a,0.))


def run(tag):
    import pandas as pd
    import evaluate as ev
    from advice import signed
    f = ev.design()
    y = f.gap.values
    large = abs(y)>=1
    conflict = large & (y*f.st.values>0)
    i = 2*(6*f.person+f.song1-1).to_numpy()
    j = 2*(6*f.person+f.song2-1).to_numpy()
    with np.load(ROOT / 'cross/changes.npz') as data:
        change = {k:data[k] for k in data.files}
    stress = pd.read_csv(ROOT / 'controls/guard-pairs.csv')
    tt = pd.read_csv(ROOT / 'personal-pairs.csv')
    estimates = []
    for path in (ROOT / tag / 'conv').glob('r*-*-*/stress.npz'):
        with np.load(path) as a:
            estimates.append(a['prediction'])
    assert len(estimates)==80
    support = signed(np.mean(estimates, 0))
    rows, controls, private = [], [], []
    for mode, songs, personal, tests in solve_speech():
        for k, path in enumerate(['clean','medium']):
            h = change['041-'+path]
            n = (change['richer-'+path]+change['recheck-'+path])/2
            c = change['full-conv-'+path]
            s = 9*(songs[i+k]-songs[j+k])
            for method, v in variants(h,n,c,s).items():
                use = (abs(y)>1.e-6) & (v!=0.)
                hit = v*y>0
                rows.append(dict(mode=mode, path=path, method=method, n=use.sum(), right=(use & hit).sum(),
                                 large=(large & use).sum(), misses=(large & use & ~hit).sum(),
                                 conflict=(conflict & use).sum(), conflict_right=(conflict & use & hit).sum()))
        for method, v in variants(stress.hybrid.values,stress.neural.values,support,signed(tests)).items():
            counts = pd.Series(v!=0).groupby(stress.case).sum()
            controls.append(dict(mode=mode, method=method, **counts.to_dict()))
        p = personal.reshape(8, 4)
        offsets = 9*(p[tt.heavy,tt.mic2]-p[tt.light,tt.mic1])
        for method, v in variants(tt.hybrid.values,tt.neural.values,tt.support.values,offsets).items():
            if method == 'guard':
                assert np.array_equal(v!=0, tt.advise.values)
            for same in (True,False):
                use = (v!=0) & (tt.same.values==same)
                private.append(dict(mode=mode, method=method, same=same, n=use.sum(), wrong=(use & (v<0)).sum()))
    for name, result in [('songs',rows), ('controls',controls), ('personal', private)]:
        df = pd.DataFrame(result)
        df.to_csv(ROOT / 'pitch-pairs' / ('transfer-'+name+'.csv'), index=False)
        print(df[df['mode']=='conflict'].to_string(index=False))


if __name__ == '__main__':
    if sys.argv[1] == '--pack':
        pack()
    else:
        run(sys.argv[1])
