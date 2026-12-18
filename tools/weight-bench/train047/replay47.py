"""Replay the private full-data checkpoints on stored features or a complete audio file."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from scipy.special import expit
from panel47 import OUT, FOLDS, REPLAY, inputs, features, KEEP
from kernel47 import matrix
from sweep47 import MODEL, PANEL
from evaluate47 import PAIRS


class Replay:
    def __init__(self,a,h,s):
        self.raw = {'a':np.asarray(a,float),'h':np.asarray(h,float),'s':np.asarray(s,float)}
        x = np.c_[self.raw['a'],self.raw['h']]
        assert x.shape[1]==410 and self.raw['s'].shape==(len(x),120)
        assert np.isfinite(x).all() and np.isfinite(self.raw['s']).all()
        with np.load(FOLDS) as f:
            z = (x-f['route_mu'])/f['route_sd']
            self.route = (z@f['route_w'].T+f['route_b']).argmax(1)
        self.cache = {}

    def model(self,name):
        if name in self.cache:
            return self.cache[name]
        kind,view,_,_ = PANEL[name]
        x = features(view,self.raw,self.raw['s'])
        with np.load(MODEL/(name+'.npz')) as file:
            assert np.array_equal(file['train'],KEEP)
            keys = [tuple(row) for row in file['settings']]
            p = np.full((len(keys),len(x)),np.nan)
            for arm in np.unique(self.route):
                ix = self.route==arm
                def get(key):
                    return file[f'{arm}_{key}']
                z = (x[ix]-get('mean'))/get('sd')
                if kind=='k':
                    co = get('coeff')
                    v = matrix(z.clip(-5,5),get('basis'))
                    p[:,ix] = (co[:,:1]+co[:,1:]@v.T).clip(1,7)
                else:
                    v = z.clip(-4,4).astype('f')
                    for i in [0,2,4]:
                        v = v@get('p'+str(i))+get('p'+str(i+1))
                        if i<4:
                            v *= expit(v)
                    p[:,ix] = 1+6*expit(v[...,0]).mean(1)
            assert np.isfinite(p).all()
        self.cache[name] = dict(zip(keys,p))
        return self.cache[name]

    def get(self,name,a,b,side=0):
        if name in PAIRS:
            return np.mean([self.get(k,a,b,side) for k in PAIRS[name]],axis=0)
        return self.model(name)[a,b,side]

    def predict(self,key):
        if key.startswith('cross/'):
            from cross47 import combine
            pairs = json.loads((OUT/'cross.json').read_text(encoding='utf-8'))[key]
            g = expit((4-self.get('density',1,1))/.35)
            return np.mean([combine(self.get(n,i,i),self.get(k,j,j),g,key.split('/')[1])
                            for n,i,k,j in pairs],axis=0)
        group,name,ratios,*side = key.split('/')
        a,b = map(int,ratios.split('-'))
        if group in ['feature','specialist']:
            left,right = name.split('~')
            g = expit((4-self.get('density',1,1))/.35)
            s = int(group=='specialist')
            return g*self.get(left,a,a,-s)+(1-g)*self.get(right,b,b,s)
        return self.get(name,a,b,{'L':-1,'H':1}[side[0]] if side else 0)


def verify():
    data = inputs(True)
    engine = Replay(*(data[k][REPLAY] for k in ['a','h','s']))
    with np.load(FOLDS) as f:
        np.testing.assert_array_equal(engine.route,f['routes'][-1,REPLAY])
    err = 0.
    count = 0
    for file in ['predictions.npz','cross.npz']:
        with np.load(OUT/file) as f:
            for key,p in zip(f['names'],f['replay']):
                if key.startswith(('nested/','earlier/')):
                    continue
                delta = abs(engine.predict(key)-p).max()
                err = max(err,delta)
                assert delta<.00005,(key,delta)
                count += 1
    print('Verified',count,'fixed specifications on',len(REPLAY),'paths, max absolute gap',err)


def wave(path):
    import soundfile as sf
    from channels import measure,resample
    from source47 import source
    x,sr = sf.read(path,always_2d=True)
    u = resample(x.mean(1),sr,44100)
    with TemporaryDirectory(dir=OUT) as tmp:
        dest = Path(tmp)/'file.npz'
        measure(dest,'file',['test'],[u])
        s = source(np.ascontiguousarray(resample(u,44100),float))
        with np.load(dest) as f:
            return Replay(f['x'],f['reduced'],s['vals'][None])


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('file',nargs='?')
    parser.add_argument('--models',nargs='+',default=[f'pair/ordinary/{a}-{a}' for a in (1,2,3,5)])
    args = parser.parse_args()
    if args.file is None:
        verify()
    else:
        engine = wave(args.file)
        for key in args.models:
            print(key,round(engine.predict(key)[0],5))
