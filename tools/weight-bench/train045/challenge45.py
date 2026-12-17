"""Audit changes on synthetic factors. No perception targets assigned to synthetic audio."""
import numpy as np
import pandas as pd
from scipy.special import expit
from scipy.stats import spearmanr
from data45 import ROOT,PREV,BLOCKS,FOCUS,load,inputs,rules,TARGETS
from factorial import CELLS
from prepare45 import CASES


def saved(a,name):
    with np.load(ROOT/(name+'.npz')) as file:
        v = ((a-file['mean'])/file['scale']).clip(-4,4).astype('f')
        for i in [0,2,4]:
            v = v @ file[f'param{i}']+file[f'param{i+1}']
            if i<4:
                v *= expit(v)
        return v.mean(0)*file['spread']+file['typ']


def predict(x):
    out = {'fixed':rules(x)}
    for mode in ['solo','focus']:
        z = []
        for key in TARGETS:
            a = inputs(x,BLOCKS if mode=='solo' else FOCUS[key])
            z.append(saved(a,mode+'-'+key))
        out[mode] = np.column_stack(z)
    for mode in ['shared','wide']:
        out[mode] = saved(inputs(x,BLOCKS),mode)
    for key,v in out.items():
        assert v.shape==(len(x['pitch']),5) and np.isfinite(v).all()
    return out


def controls(name):
    rows = []
    for i in range(71,108):
        with np.load(ROOT/name/f'{i}.npz') as raw:
            if name=='factorial':
                assert np.array_equal(raw['cells'],CELLS)
            rows.append({k:raw[k] for k in raw.files if k not in ('cells','rec')})
    return {k:np.vstack([v[k] for v in rows]) for k in rows[0]}


def grid():
    x = controls('factorial')
    hz = x['pitch'][:,0].reshape(37,3,3,3)
    print('Median measured pitch step',np.median(12*np.diff(hz,axis=1)))
    rows = []
    for name,p in predict(x).items():
        v = p.reshape(37,3,3,3,5)
        for j,key in enumerate(TARGETS):
            z = v[...,j]
            delta = z[:,:,:,2]-z[:,:,:,0]
            sizes = z[:,:,0,:]-z[:,:,2,:]
            pitches = z[:,2,:,:]-z[:,0,:,:]
            # Change only one factor at a time. The extreme pairing is the
            # high-resonance/boosted vs low-resonance/attenuated contrast.
            cross = z[:,:,2,2]-z[:,:,0,0]
            rows.append(dict(method=name,target=key,tilt_up=(delta>0).sum(),size_up=(sizes>0).sum(),
                             cross_up=(cross>0).sum(),cross_down=(cross<0).sum(),
                             pitch_abs=np.median(abs(pitches)),tilt_abs=np.median(abs(delta)),
                             size_abs=np.median(abs(sizes)),pitch_up=(pitches>0).sum()))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/'factorial.csv',index=False)
    print(result[result.target.isin(['weight','size'])].round(3).to_string(index=False))


def stress():
    rows = []
    for name,p in predict(controls('ears')).items():
        for j,key in enumerate(TARGETS):
            v = p[:,j].reshape(37,len(CASES))
            for ix,case in enumerate(CASES[1:],1):
                ref = CASES.index('resynth') if case in ('low','high') else 0
                changes = abs(v[:,ix]-v[:,ref])
                flips = None
                if key=='weight' and name!='fixed':
                    b = np.digitize(v,[3.4,4.6])
                    flips = (b[:,ix]!=b[:,ref]).sum()
                rows.append(dict(method=name,target=key,case=case,median=np.median(changes),
                                 p90=np.quantile(changes,.90),flips=flips))
    pd.DataFrame(rows).to_csv(ROOT/'stress.csv',index=False)


def discordant():
    m,x,y,_ = load()
    d = rules(x)
    use = np.isfinite(y[:,4])
    for mic in range(2):
        j = np.flatnonzero(use&(np.arange(len(y))%2==mic))
        people = m.speaker.to_numpy()[j//2]
        print('Contact fixed, within-person rank correlation',mic,np.median([
            spearmanr(d[j[people==s],4],y[j[people==s],4]).statistic for s in np.unique(people)]))
    # Identify unusual weight/resonance combinations from original audio
    # only. Size here is an estimate, never a human-rated label.
    with np.load(ROOT/'networks.npz') as data:
        methods = {k:data[k][:260,0] for k in data.files}
        size = data['solo'][:260:2,1]
    with np.load(PREV/'repeated.npz') as data:
        methods['044_blend'] = 1+6*data['blend_reduced']
    with np.load(ROOT/'stack.npz') as data:
        methods['add_G'] = 1+6*data['add_G']
    truth = np.digitize(y[:260:2,0],[3.4,4.6])
    rows = []
    for criterion,s in [('LP',d[:260:2,1]),('network',size)]:
        split = np.median(s)
        for category,take in [('large_light',(s>=split)&(truth==0)),('small_heavy',(s<split)&(truth==2)),
                              ('small_light',(s<split)&(truth==0)),('large_heavy',(s>=split)&(truth==2))]:
            for name,p in methods.items():
                for mic in range(2):
                    predicted = np.digitize(p[mic::2],[3.4,4.6])
                    rows.append(dict(method=name,size=criterion,category=category,mic=mic,n=take.sum(),
                                     correct=((predicted==truth)&take).sum()))
    df = pd.DataFrame(rows)
    df.to_csv(ROOT/'discordant.csv',index=False)
    print(df.query("method=='044_blend' and mic==0").to_string(index=False))


if __name__=='__main__':
    grid()
    stress()
    discordant()
