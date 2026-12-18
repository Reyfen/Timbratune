"""Audio-only extraction and replay. Listener annotations never enter the predictions."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from argparse import ArgumentParser
from pathlib import Path
import time
import numpy as np
import pandas as pd
import soundfile as sf
from freeze import KEYS,DEST,digest,verify

CACHE = DEST/'features'


def work(paths,lock):
    from frames49 import extract,resample,RATE
    from pulse49 import features
    waves = []
    for path in paths:
        x,sr = sf.read(path)
        assert x.ndim==1 and sr>=16000
        waves.append(resample(x,sr,RATE))
    try:
        values = extract(waves,DEST/'scratch',whole=True)
    except Exception as exc:
        if len(paths)>1:
            return sum([work([p],lock) for p in paths],[])
        return [(paths[0].stem,type(exc).__name__)]
    failures = []
    for i,(path,v) in enumerate(zip(paths,waves)):
        assert values['meta'][i].tolist()==[i,len(v),0,len(v)]
        try:
            pulse = features(resample(v,RATE))
        except (ValueError,AssertionError,IndexError) as exc:
            failures.append((path.stem,type(exc).__name__))
            continue
        file = CACHE/(path.stem+'.npz')
        temp = file.with_suffix('.partial')
        with temp.open('wb') as f:
            np.savez(f,lock=lock,a=values['a'][i],h=values['h'][i],s=values['s'][i],
                     seconds=len(v)/RATE,pulse=pulse,digest=digest(path))
        temp.replace(file)
    return failures


def score(paths,lock):
    from time49 import predict
    from replay49 import evaluate
    items = []
    for path in paths:
        file = CACHE/(path.stem+'.npz')
        if not file.exists():
            continue
        with np.load(file) as raw:
            assert raw['lock']==lock and raw['digest']==digest(path)
            items.append(dict(raw)|{'name':path.stem})
    if not items:
        raise RuntimeError('No valid audio')
    x = np.stack([np.r_[v['a'],v['h'],v['s']] for v in items]).astype(float)
    p = predict(x)
    seconds = np.asarray([v['seconds'] for v in items])
    h = np.stack([v['pulse'] for v in items])
    scores = evaluate(p,h,x[:,0],seconds)
    assert np.isfinite(scores).all() and scores.min()>=1 and scores.max()<=7
    np.testing.assert_allclose(scores[:,0],p.mean(-1))
    out = pd.DataFrame(scores,columns=KEYS)
    out['id'] = [v['name'] for v in items]
    out['speaker'] = out.id.str.split('_').str[0]
    out['seconds'] = seconds
    out['pitch'] = 2**x[:,0]
    out['lock'] = lock
    return out


def main():
    parser = ArgumentParser()
    parser.add_argument('corpus',choices=['vctk','libri'])
    parser.add_argument('--workers',type=int,default=5)
    parser.add_argument('--batch',type=int,default=10)
    parser.add_argument('--include',default='*.flac')
    parser.add_argument('--extract-only',action='store_true')
    args = parser.parse_args()
    lock = verify()
    files = sorted((DEST/args.corpus).glob(args.include))
    assert files and all(p.parent==DEST/args.corpus and p.suffix=='.flac' for p in files)
    CACHE.mkdir(exist_ok=True,parents=True)
    jobs = [p for p in files if not (CACHE/(p.stem+'.npz')).exists()]
    print(args.corpus,len(files),len(jobs),'new',flush=True)
    failures = []
    start = time.monotonic()
    if jobs:
        with ProcessPoolExecutor(args.workers) as pool:
            tasks = [pool.submit(work,jobs[i:i+args.batch],lock) for i in range(0,len(jobs),args.batch)]
            for j,f in enumerate(as_completed(tasks),1):
                failures.extend(f.result())
                if j%5==0 or j==len(tasks):
                    print(j,len(tasks),len(failures),'failed',round(time.monotonic()-start,1),flush=True)
    if failures:
        print(failures)
    if not args.extract_only:
        assert args.include=='*.flac'
        out = score(files,lock)
        out.to_csv(DEST/f'{args.corpus}-scores.csv',index=False)
        print(len(out),'scores',out.speaker.nunique(),'readers')


if __name__=='__main__':
    main()
