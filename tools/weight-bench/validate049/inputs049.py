"""Assemble fixed cached speech measurements. Keep speakers and variants aligned."""
import numpy as np
import pandas as pd
from freeze import DEST,OUT,verify
from order032 import TEMP
from frames032 import ROOT
from panel47 import inputs,ALL,KEEP,EXT,plan
from time49 import pack,read,DIR,OLD
from train043.controls import CASES,DEST as EARS


def external(corpus,lock):
    t = pd.read_csv(DEST/f'{corpus}-scores.csv',dtype={'speaker':str})
    assert t.lock.eq(lock).all()
    features = []
    for key in t.id:
        f = read(DEST/f'features/{key}.npz')
        assert str(f['lock'])==lock
        features.append(np.r_[f['a'],f['h'],f['s']])
    x = np.asarray(features,float)
    np.testing.assert_allclose(2**x[:,0],t.pitch)
    if corpus=='libri':
        old = [float((TEMP/f'{k}.txt').read_text()) for k in t.id]
    else:
        old = pd.read_csv(ROOT/'frames.csv').set_index('id').loc[t.id].legacy.to_numpy()
    return dict(x=x,id=t.id.to_numpy(str),old=np.array(old),base=t.adjusted.values)


if __name__=='__main__':
    lock = verify()
    raw = inputs(True)
    combined = read(DIR/'combined.npz')
    ix = [*range(10),25,26,27,28,29,30]
    x = pack(raw)[ALL[KEEP][:,ix]]
    np.testing.assert_array_equal(combined['keep'],KEEP)
    np.testing.assert_array_equal(combined['y'],raw['y'][KEEP])
    old = read(OUT/'weight046/channel-scores.npz')['032'][KEEP]
    teacher = pack(raw)[EXT]
    ears = np.vstack([pack(read(OLD/f'ears/{i}.npz')) for i in range(71,108)])
    eold = np.asarray([read(EARS/str(i)/(name+'.npz'))['v032'] for i in range(71,108) for name in CASES])
    matched = np.vstack([pack(read(OLD/f'matched/{i}.npz'))[4:8] for i in range(8)])
    told = np.concatenate([read(OLD/f'matched/inputs-{i}.npz')['v032'][4:8] for i in range(8)])
    for name,z in [('tt',matched),('ears',ears),('teacher',teacher)]:
        key = {'tt':'matched','teacher':'external'}.get(name,name)
        ctx = read(OLD/(key+'.npz'))['context']
        if name=='tt':
            ctx = ctx.reshape(8,5,4,25)[:,1].reshape(-1,25)
        np.testing.assert_allclose(ctx[-len(z):,14],z[:,0],atol=1.e-5)
    data = dict(x=x,old=old,base=combined['p'][-1],blocks=plan()[:,KEEP],y=combined['y'],seconds=combined['seconds'])
    np.savez(ROOT/'dev.npz',**data)
    for name,z,release in [('ears',ears,eold),('tt',matched,told),('teacher',teacher,None)]:
        np.savez(ROOT/f'{name}.npz',x=z,base=combined[name][-1],**({} if release is None else dict(old=release)))
    for corpus in ['vctk','libri']:
        data = external(corpus,lock)
        print(corpus,len(data['id']),flush=True)
        np.savez(ROOT/f'{corpus}.npz',**data)
