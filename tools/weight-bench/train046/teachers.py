"""External speech check on Berkeley's public VVD examples. No fitting on examples."""
import os
import sys
import time
import numpy as np
import pandas as pd
import soundfile as sf
from grid import BENCH,ROOT,TARGETS,save
from audio46 import analyze
from acoustic import resample
from portable import predict
from confidence_noise import degrade
from teachers_fetch import DIR

STEPS = ['high-high-low','high-med-low','med-med-low','med-med-med',
         'low-med-med','low-low-med','low-low-high']
CHANGES = np.array(['resonance','pitch','weight','pitch','resonance','weight'])
RUN = '5ada28537ee982'


def generate():
    import torch
    os.environ['HF_HOME'] = str(BENCH/'obj/weight043/hf')
    os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
    torch.set_num_threads(1)
    sys.path.insert(0,str(BENCH/'train043'))
    import compare
    from train044.extract import analyze as prior
    cam = large = None
    start = time.monotonic()
    for person in range(1,4):
        for phrase in ['hit','key']:
            for j,step in enumerate(STEPS):
                key = f'{person:03d}/{step}/{phrase}.wav'
                x,rate = sf.read(DIR/key,always_2d=True)
                x = resample(x.mean(1),rate,44100)
                for c in range(2):
                    dest = DIR/'measure'/f'{person}-{phrase}-{j}-{c}.npz'
                    if dest.exists():
                        continue
                    if cam is None:
                        cam = compare.controls.session()
                        large = compare.load('cpu')
                    v = x if not c else degrade(x,'medium',person-1,key,key)
                    z = compare.measure(v,cam,large)
                    extra = prior(v,True)
                    a = analyze(resample(v,44100),TARGETS)
                    save(dest,**z,**{k:a[k] for k in TARGETS},**{k:extra[k] for k in ['flat_cam','reduced']})
                print(key,round(time.monotonic()-start,1),flush=True)
    records = []
    features = {k:[] for k in TARGETS+['flat_cam','reduced']}
    for person in range(1,4):
        for phrase in ['hit','key']:
            for j in range(len(STEPS)):
                for c in range(2):
                    with np.load(DIR/'measure'/f'{person}-{phrase}-{j}-{c}.npz') as raw:
                        records.append({k:raw[k] for k in raw.files if k not in features})
                        for k in features:
                            features[k].append(raw[k])
    scale = compare.setup(records,RUN)
    pairs = [compare.compare(records[i],records[i+2],scale) for i in range(len(records)) if i%14<12]
    result = {k:np.array([p[k] for p in pairs]) for k in ['release','dev','assisted','advise','hybrid','neural']}
    result.update({k:np.stack(v) for k,v in features.items()})
    result['x'] = np.stack([r['x'][:374] for r in records])
    for name in ['seconds','semitones']:
        result[name] = np.array([r[name] for r in records])
    save(DIR/'trials.npz',**result)


def changes(x):
    return np.diff(x.reshape(6,7,2),axis=1).reshape(36,2)


def evaluate():
    from common import speech,kernel,weights
    from networks import fit
    from opposed import indicators,laplacian,predict as forward
    from itertools import combinations
    from grid import PRIOR,inputs
    raw = np.load(DIR/'trials.npz')
    seconds = raw['seconds'][::2]
    print('Duration seconds',np.quantile(seconds,[0,.5,1]),flush=True)
    methods = {k:raw[k].reshape(36,2) for k in ['release','dev','hybrid','neural','assisted']}
    methods['pitch'] = -changes(raw['semitones'])
    parts = {k:predict(k,raw[k]) for k in TARGETS}
    for model,z in parts['weight'].items():
        methods[model] = changes(z)
    for k in TARGETS[1:]:
        methods[k] = changes(parts[k]['ridge'])
    f,y,_,long,_ = speech()
    xx,_ = inputs('weight')
    for name,z in zip(['aux','mel','cam','flat_cam'],[raw['x'][:,:22],raw['x'][:,22:182],
                                                   raw['x'][:,182:],raw['flat_cam']]):
        f[name] = np.vstack([f[name],z])
    f['own'] = np.vstack([u[:,[134,141]].reshape(len(u),-1)
                          for u in [xx.reshape(260,288,-1),raw['weight']]]).astype(float)
    tr,te = np.arange(260),np.arange(260,344)
    matrices = {k:kernel(f[k],tr) for k in ['aux','cam','mel','flat_cam','own']}
    base = (matrices['aux']+matrices['cam']+matrices['mel'])/3
    flat = .5*base+.3*matrices['flat_cam']+.2*matrices['own']
    w = weights(y.repeat(2),long.repeat(2))
    ref = []
    for i in range(130):
        with np.load(PRIOR/f'libri/{i}.npz') as z:
            ref.append([z['pitch'][0,0],z['dsp'][0,1]])
    p,s = np.array(ref).T
    a,b = np.array(list(combinations(range(130),2))).T
    mask = indicators(1+6*y,p,s,a,b)
    S = np.diag(w+2.)
    S[tr,tr^1] = -2.
    for name,K,A in [('acoustic',base,S),('pair',base,S+4*laplacian(130,a,b,mask['all'])),
                     ('conflict',flat,S+4*laplacian(130,a,b,mask['either']))]:
        methods[name] = changes(forward(K,A,1+6*y.repeat(2),tr,te))
    _,harm = fit(f['reduced'],y.repeat(2),long.repeat(2),np.ones((1,260),bool),'cpu',extra=raw['reduced'])
    methods['harmonics'] = changes(1+6*harm)
    methods['044_refit'] = (methods['acoustic']+methods['harmonics'])/2
    methods['assisted_pair'] = .75*methods['assisted']+.25*methods['pair']
    focus = np.tile(CHANGES,6)=='weight'
    rows = []
    for name,d in methods.items():
        for c in range(2):
            u = d[:,c]
            # Relative sensitivity to a teacher's weight step versus other steps.
            v = u[focus]
            order = (v[:,None]>abs(u[~focus])).mean()
            step = u.reshape(6,6)
            rows.append(dict(method=name,mic=c,correct=(v>0).sum(),first=(v[::2]>0).sum(),
                             second=(v[1::2]>0).sum(),weight_delta=np.median(v),
                             pitch_abs=np.median(abs(step[:,[1,3]])),
                             resonance_abs=np.median(abs(step[:,[0,4]])),
                             exceeds_other=order,endpoint=(step.sum(1)>0).sum(),
                             teacher_positive=(v.reshape(3,4).mean(1)>0).sum()))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/'teachers.csv',index=False)
    save(ROOT/'teachers.npz',**methods)
    print(result.round(3).to_string(index=False))
    advice = raw['advise'].reshape(36,2).astype(bool)
    audit = []
    for c in range(2):
        pitch = abs(methods['pitch'][:,c])
        for kind in ['weight','resonance','pitch']:
            active = np.tile(CHANGES,6)==kind
            for name,subset in [('all',active),('within_one',active&(pitch<=1))]:
                a = advice[subset,c]
                p = methods['assisted'][subset,c]
                audit.append(dict(mic=c,change=kind,subset=name,n=len(p),
                                  pitch_median=np.median(pitch[subset]) if len(p) else np.nan,
                                  advised=a.sum(),heavier=(p>0).sum(),heavier_advised=(a&(p>0)).sum()))
    audit = pd.DataFrame(audit)
    print(audit.round(3).to_string(index=False))
    audit.to_csv(ROOT/'teacher-audit.csv',index=False)


if __name__=='__main__':
    if not (DIR/'trials.npz').exists():
        generate()
    evaluate()
