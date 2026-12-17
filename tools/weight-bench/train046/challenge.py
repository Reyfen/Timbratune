"""Separate changes to the source from changes after recording. No new weight labels."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import argparse
import time
import numpy as np
from scipy import signal
import pyworld
from audio46 import analyze,track
from acoustic import resample,FS
from grid import ROOT,save
from train043.controls import jobs,source,controls,CASES
from virtual_mics import MICS,F,filtered
from confidence_noise import degrade
from songs import clips

FACTORS = [(-7,-5,-2,0,2,5,7),(.85,.9,1.,1.1,1.15),(-8,-4,0,4,8),
           tuple(range(6)),(-4,0,5,10),(0,30,20,12),(0,.2,.4),(1.,2.,4.)]
BASE = (0,1.,0,0,0,0,0,1.)
MIC = list(MICS.values())+[[0,0,0,0,-1,-2,1,-1,-7,-15]]


def design(person):
    rng = np.random.default_rng(46100+person)
    # Anchor cells isolate the effect of one factor. For a combined perturbation,
    # always retain the same synthetic source before microphone processing.
    cases = [BASE]
    for j,axis in enumerate(FACTORS):
        for v in axis:
            if v!=BASE[j]:
                cases.append((*BASE[:j],v,*BASE[j+1:]))
    for _ in range(20):
        row = tuple(axis[rng.integers(len(axis))] for axis in FACTORS)
        cases.extend([(*row[:3],*BASE[3:]),row])
    return cases


def mixed(person,paths):
    x = source(paths[0])
    x = np.ascontiguousarray(resample(x,44100),dtype=float)
    f,t = track(x)
    envelope = pyworld.cheaptrick(x,f,t,FS,f0_floor=70)
    ap = pyworld.d4c(x,f,t,FS,fft_size=2*(envelope.shape[1]-1))
    freq = np.linspace(0,FS/2,envelope.shape[1])
    slope = np.clip(np.log2(np.maximum(freq,500.)/500.)/2.5,0.,1.)
    warped = {warp:np.stack([np.interp(freq/warp,freq,row) for row in envelope])
              for warp in FACTORS[1]}
    rng = np.random.default_rng(46000+person)
    prev = None
    for row in design(person):
        semis,warp,boost,mic,near,snr,room,comp = row
        if prev!=row[:3]:
            sp = warped[warp]*(10**(boost*slope/10.))
            dry = pyworld.synthesize(f*(2**(semis/12)),sp,ap,FS)
            prev = row[:3]
        levels = np.array(MIC[mic])+near/(1+(np.array(F)/280)**4)
        v = filtered(dry.copy(),levels)
        if room:
            v[110:] += room*v[:-110].copy()
            v[370:] += room*.6*v[:-370].copy()
        if snr:
            noise = signal.lfilter([1],[1,-.93],rng.normal(size=len(v)))
            v += noise*np.linalg.norm(v)/np.linalg.norm(noise)*10**(-snr/20)
        if comp>1:
            level = np.sqrt(np.maximum(0,signal.fftconvolve(v*v,np.ones(800)/800,mode='same')))
            v *= np.maximum(1,level/np.sqrt((v*v).mean()))**(1/comp-1)
        yield v/max(1.,abs(v).max()/.93)


def simple(person,paths):
    for name,x in controls(person,paths):
        yield resample(x/max(1.,abs(x).max()/.93),44100)


def worker(job):
    mode,person,paths = job
    dest = ROOT/mode/f'{person}.npz'
    if dest.exists():
        return mode,person
    values = []
    if mode=='songs':
        for info,x in clips(person):
            i = int(info['rec_id'].split('_')[0][2:])
            for path,v in enumerate([x,degrade(x,'medium',i%4,info['rec_id'],info['rec_id'])]):
                values.append(((i,path),analyze(resample(v,44100),['weight'])['weight']))
        save(dest,weight=np.stack([v for _,v in sorted(values)]))
    else:
        generate = simple if mode=='controls' else mixed
        targets = ['weight','size','impression','contact','breath'] if mode=='controls' else ['weight']
        for v in generate(person,paths):
            values.append(analyze(v,targets))
        z = {k:np.stack([a[k] for a in values]) for k in targets}
        save(dest,cases=np.array(CASES if mode=='controls' else design(person)),**z)
    return mode,person


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=5)
    parser.add_argument('--modes',nargs='+',default=['controls','songs','mixed'])
    args = parser.parse_args()
    schedule = []
    for mode in args.modes:
        schedule.extend([(mode,i,None) for i in range(1,7)] if mode=='songs' else
                        [(mode,i,path) for i,path in jobs()])
    start = time.monotonic()
    with ProcessPoolExecutor(args.workers) as pool:
        for i,k in enumerate(pool.map(worker,schedule),1):
            print(k,i,len(schedule),round(time.monotonic()-start,1),flush=True)
