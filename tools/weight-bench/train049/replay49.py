"""Private, offline WAV comparisons. Profiles and waveforms are never written to the report."""
from argparse import ArgumentParser
from pathlib import Path
import numpy as np
import soundfile as sf
from frames49 import extract,resample,RATE,SCHEMES,DIR
from time49 import pack,read,predict,summarize
from bias49 import variants,METHODS
from combined49 import adjusted,mix
from phase49 import predict as corrected
from pulse49 import features


def signal(path,reference=False):
    v,sr = sf.read(path,always_2d=True)
    u = resample(v.mean(1),sr,RATE)
    if len(u)<(3 if reference else 2)*RATE or not np.isfinite(u).all() or abs(u).max()<1.e-6:
        raise ValueError('Use at least two seconds of speech and three for the optional reference')
    if reference:
        start = (len(u)-3*RATE)//2
        u = u[start:start+3*RATE]
    return u


def evaluate(p,x,f0,seconds):
    base = p.mean(-1)
    lead = corrected(x,base,read(DIR/'lead-fit.npz'))
    adj = adjusted(x,f0,base,read(DIR/'adjusted-fit.npz'))
    return np.stack([base,mix(base,p[...,2],seconds),mix(lead,p[...,2],seconds),
                     mix(adj,p[...,2],seconds)],axis=-1)


def compare(file,reference=None,windows=False):
    if reference and reference.samefile(file):
        raise ValueError('Use a different recording for calibration or skip it')
    u = signal(file)
    seconds = len(u)/RATE
    tmp = DIR/'scratch'
    result = extract([u],tmp,whole=not windows)
    whole = np.flatnonzero(result['meta'][:,3]-result['meta'][:,2]==len(u))
    assert len(whole)==1
    i = whole[0]
    x = pack(result)
    p = predict(x)
    f = features(resample(u,RATE))
    scores = evaluate(p[i],f,x[i,0],seconds)
    print(f'{seconds:.1f} seconds. Research scale from 1 light to 7 heavy.')
    if seconds<10:
        print('Short sample. Treat this as a preview.')
    print('Split, focused heads and even pair  ','  '.join(f'{v:.3f}' for v in p[i]))
    for key,v in zip(['Three-way reference','Duration alone','Duration and phase',
                      'Duration and pitch-adjusted phase'],scores):
        print(f'{key:<36}{v:.3f}')
    if windows:
        values = summarize(result,np.c_[p,p.mean(1)])[0,:,0,-1]
        print('Three-way window means')
        for k,v in zip(SCHEMES,values):
            print(f'{k:<36}{v:.3f}')
    if reference:
        other = extract([signal(reference,True)],tmp,whole=True)
        a = variants(x[whole],pack(other),read(DIR/'bias-fit.npz'),read(DIR/'profile-fit.npz'))
        print('Separate profile experiments on the three-way reference')
        for k,v in zip(METHODS,a[:,0]):
            print(f'{k:<36}{v:.3f}')
    else:
        print('Calibration skipped.')


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('file',type=Path)
    parser.add_argument('--reference',type=Path)
    parser.add_argument('--windows',action='store_true')
    args = parser.parse_args()
    compare(args.file,args.reference,args.windows)
