"""Persistent 0.4.9 adjusted scorer. Binary PCM and frozen feature rows in, JSON lines out."""
import os
from pathlib import Path
import sys
import json
import struct
from concurrent.futures import ThreadPoolExecutor

BENCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCH/'train046'))
from pipeline46 import environment

env = environment()
for name in ['OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'PYTHONUTF8',
             'HF_HUB_OFFLINE', 'HF_HOME', 'HF_HUB_DISABLE_TELEMETRY']:
    os.environ[name] = env[name]
sys.path[:0] = [str(BENCH/d) for d in ['validate049','train049','train048','train047/study','train047']]
sys.path[5:5] = env['PYTHONPATH'].split(os.pathsep)

import numpy as np
from freeze import verify
from channels import summarize, resample, prepare, extract, session
from source_features import track, simplify
from source47 import source
from pulse49 import frames, interpolate, tract, phasors, FS
from time49 import read, DIR, predict
from combined49 import adjusted, mix


def aux(rows, n_bins):
    # Same columns and 12 s chunk boundaries as train042.prepare.feature, in memory.
    m = np.c_[rows[:,1:8],rows[:,10:12],rows[:,8]-rows[:,9]]
    block = np.floor(rows[:,0]/12).astype(int)
    out = []
    for i in range((n_bins+95)//96):
        keep = block==i
        q = np.nanpercentile(m[keep] if keep.any() else m,[25,50,75],axis=0)
        out.append(np.r_[q[1],q[2]-q[0],keep.mean(),rows[:,11].mean()])
    return np.asarray(out,dtype='f')


def phase_only(x, ft):
    # The frozen adjusted fit consumes only positions 30:66 of pulse49.features.
    # Omit the unused pulse morphology and order-12 and order-20 filters.
    p = frames(x,ft)
    idx,hz,a = (p[k][p['w'][1]>0] for k in ['ix','hz','a'])
    part = interpolate(x,idx,hz,6)
    h = np.fft.rfft(part*np.hanning(part.shape[1]))[:,6:61:6]
    z = np.exp(-1j*(2*np.pi*hz[:,None]*np.arange(1,11)/FS))
    response = np.polynomial.polynomial.polyval(z,tract(a,16).T[:,:,None],tensor=False)
    vals = np.zeros(86)
    for start,series in [(30,h),(48,h*response/(1-.99*z))]:
        rho = phasors(series).mean(0)
        vals[start:start+18] = np.r_[rho.real,rho.imag,abs(rho)]
    return vals


class CachedHeads:
    """Load just the routes and fitted layers of the five frozen component models once."""
    def __init__(self):
        from replay47 import FOLDS, MODEL, KEEP
        from time49 import NAMES
        from panel47 import OUT
        with np.load(FOLDS) as data:
            self.mu,self.sd,self.w,self.b = (data['route_'+k] for k in ('mu','sd','w','b'))
        cross = json.loads((OUT/'cross.json').read_text(encoding='utf-8'))
        self.light, self.even = [cross[name] for name in (NAMES[0],NAMES[2])]
        names = {'k-a-density','n-h-density'}
        for n,_,k,_ in self.light+self.even:
            names.update((n,k))
        self.files = {}
        for name in names:
            with np.load(MODEL/(name+'.npz')) as file:
                np.testing.assert_array_equal(file['train'],KEEP)
                self.files[name] = {k:file[k] for k in file.files if k=='settings' or k[0].isdigit()}
        if NAMES[1]!='specialist/n-h-density~k-a-density/5-5':
            raise RuntimeError('Unexpected frozen head selection')

    def predict(self,x):
        from replay47 import PANEL, features, matrix
        from scipy.special import expit
        a,h,s = np.split(x,[374,410],axis=1)
        raw = dict(a=a,h=h,s=s)
        arm = int((((x[:,:410]-self.mu)/self.sd)@self.w.T+self.b).argmax())
        cache = {}

        def value(name,amount,side=0):
            if name not in cache:
                kind,view,_,_ = PANEL[name]
                data = self.files[name]
                def get(key):
                    return data[f'{arm}_{key}']
                z = (features(view,raw,s)-get('mean'))/get('sd')
                if kind=='k':
                    co = get('coeff')
                    v = matrix(z.clip(-5,5),get('basis'))
                    p = (co[:,:1]+co[:,1:]@v.T).clip(1,7)
                else:
                    v = z.clip(-4,4).astype('f')
                    for i in [0,2,4]:
                        v = v@get('p'+str(i))+get('p'+str(i+1))
                        if i<4:
                            v *= expit(v)
                    p = (1+6*expit(v[...,0]).mean(1)).astype(float)
                cache[name] = dict(zip(map(tuple,data['settings']),p))
            return cache[name][amount,amount,side]

        def blend(pairs,gate):
            return np.mean([gate*value(n,i)+(1-gate)*value(k,j) for n,i,k,j in pairs],axis=0)

        n,k = 'n-h-density','k-a-density'
        g = expit((4-.5*(value(n,1)+value(k,1)))/.35)
        focus = g*value(n,5,-1)+(1-g)*value(k,5,1)
        return np.stack((blend(self.light,g),focus,blend(self.even,.5)),axis=-1)


class Scorer:
    def __init__(self):
        verify()  # Includes the cached ONNX file. Fail before any potential model download.
        self.model = session()
        self.embed = ThreadPoolExecutor(max_workers=1)
        self.params = read(DIR/'adjusted-fit.npz')
        np.testing.assert_array_equal(self.params['ids'],np.arange(30,66))
        self.heads = CachedHeads()
        probe = np.zeros((1,530))
        np.testing.assert_allclose(self.heads.predict(probe),predict(probe),atol=1.e-6)

    def score(self, wave, rows):
        x = np.ascontiguousarray(resample(wave,44100),float)
        f,t = ft = track(x)
        use = (f>=70)&(f<=600)
        # A lack of periodic speech is a gap, never a medium score.
        if use.sum()<30 or len(rows)<5:
            return dict(Score=None, Pitch=None, Age=0., Voiced=0)
        if not (use&(t>.08)&(t<t[-1]-.08)).any():
            return dict(Score=None, Pitch=None, Age=0., Voiced=0)
        age = t[-1]-t[use][-1]
        # One outstanding embedding at most. It can overlap independent source analysis.
        embedding = self.embed.submit(extract,x,self.model)
        mel = prepare.spectrogram(x)
        try:
            h = simplify(x,ft)['reduced']
        except ValueError as exc:
            # F0 can lock onto noise or a transient even when no stable cycle
            # survives the periodicity check. Keep the stream usable for the next word.
            if str(exc) not in ('No periodic frames', 'Insufficient periodic energy'):
                raise
            embedding.result()
            return dict(Score=None, Pitch=None, Age=0., Voiced=0)
        s = source(x)['vals']
        phase = phase_only(x,ft)[None]
        cam = embedding.result()[:192].astype('f')
        a = summarize(dict(mel=mel,cam=cam,aux=aux(rows,len(mel))))
        vec = np.r_[a,h,s][None].astype(float)
        pred = self.heads.predict(vec)
        raw = adjusted(phase,vec[:,0],pred.mean(-1),self.params)
        result = mix(raw,pred[:,2],len(wave)/44100).item()
        hz = np.median(f[use])
        return dict(Score=result,Pitch=hz,Age=age,Voiced=int(use.sum()))


def run():
    scorer = Scorer()
    stream = sys.stdin.buffer
    print('ready',flush=True)
    while header := stream.read(8):
        n,k = struct.unpack('<ii',header)
        if not (44100 <= n <= 180*44100 and 0<k<=n):
            raise ValueError('Unexpected packet size')
        wave = np.frombuffer(stream.read(n*8),dtype='<f8',count=n)
        rows = np.frombuffer(stream.read(k*96),dtype='<f8',count=k*12).reshape(k,12)
        # pyworld requires a writable array, supplied by the resampler.
        reply = scorer.score(wave,rows)
        print(json.dumps(reply,allow_nan=False),flush=True)


if __name__=='__main__':
    run()
