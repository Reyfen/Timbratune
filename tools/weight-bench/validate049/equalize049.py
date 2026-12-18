"""Counterfactual only. Can a channel filter derived from OTHER texts replicate the flips?"""
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd
import soundfile as sf
from scipy import signal
from scipy.ndimage import gaussian_filter1d
from disagree049 import sample,ROOT,SENTENCES,paths,diff
from frames032 import DLL,DEST,resample,measure

RATE = 44100
FREQ = np.linspace(0,RATE/2,2049)


def wave(key):
    v,sr = sf.read(DEST/'vctk'/(key+'.flac'))
    return resample(v,sr,RATE)


def envelope(key):
    _,p = signal.welch(wave(key),RATE,nperseg=4096,noverlap=2048)
    return 10*np.log10(gaussian_filter1d(p,2).clip(1.e-14))


def transfer(pair):
    diffs = np.stack([envelope(b)-envelope(a) for a,b in pair])
    eq = np.median(diffs,0)
    eq = gaussian_filter1d(eq,4)
    eq -= np.median(eq[(FREQ>=300)&(FREQ<=4000)])
    return eq.clip(-12,12)*np.clip((9000-FREQ)/2000,0,1)


def probe(job):
    key,eqs = job
    x = wave(key)
    with TemporaryDirectory(dir=ROOT) as folder:
        path = Path(folder)
        (path/'out').mkdir()
        for label,eq in eqs.items():
            fir = signal.firwin2(2049,FREQ,10**(eq/20),fs=RATE)
            v = signal.fftconvolve(x,fir,mode='same')
            v /= max(1.,abs(v).max()/.93)
            v.astype('<f8').tofile(path/(label+'.pcm'))
        subprocess.run(['dotnet',str(DLL),str(path),str(path/'out')],cwd=DLL.parent,check=True)
        return {k:measure(pd.read_csv(path/'out'/(k+'.csv')))['legacy'] for k in eqs}


def run():
    a,f,ids = sample()
    t = pd.read_csv(ROOT/'pairs.csv')
    x,y = [v.loc[ids] for v in paths(f,'023')]
    pivot = f[f.sentence.isin(SENTENCES)].pivot(index=['speaker','sentence'],columns='device',values='id').dropna()
    jobs = [pivot.loc[i,['mic1','mic2']].values for i in ids]
    assert min(map(len,jobs))>=1 and len(ids)==86
    with ThreadPoolExecutor(5) as pool:
        eqs = np.stack(list(pool.map(transfer,jobs)))
        tasks = []
        for sign,mic in [(1,x),(-1,y)]:
            for i,k in enumerate(mic.id):
                tasks.append((k,dict(matched=sign*eqs[i],wrong=sign*eqs[(i+31)%len(ids)],
                                     shared=sign*np.median(eqs,axis=0))))
        results = list(pool.map(probe,tasks))
    rows = []
    for name,u,v,records in [('forward',x,y,results[:len(x)]),('reverse',y,x,results[len(x):])]:
        z = pd.DataFrame(records,index=ids)
        z['origin'],z['real'] = u.legacy,v.legacy
        z.to_csv(ROOT/f'eq-{name}.csv',index_label='speaker')
        d = diff(a,z,z.columns)
        switched = d.origin*d.real<0
        for key in ['origin','shared','wrong','matched']:
            change = z[key]-z.origin
            observed = z.real-z.origin
            flip = d[key]*d.origin<0
            rows.append(dict(direction=name,setting=key,mae=abs(z[key]-z.real).mean(),
                             correlation=change.corr(observed) if key!='origin' else np.nan,
                             reproduced=(flip&switched).sum(),extra=(flip&~switched).sum(),
                             lost94=(flip&switched&t.legacy_only).sum(),
                             lost28=(flip&switched&t.legacy_only&(t.pitch_group=='opposed')).sum(),
                             correct=(d[key]>0).sum()))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/'equalization.csv',index=False)
    print(result.round(3).to_string(index=False))


if __name__=='__main__':
    run()
