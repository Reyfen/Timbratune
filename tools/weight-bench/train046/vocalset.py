"""External within-singer breathiness checks. No thickness labels assigned."""
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import argparse
import io
import re
import time
import zipfile

import numpy as np
import pandas as pd
import soundfile as sf
from grid import ROOT,save,BANDS
from acoustic import resample
from audio46 import analyze
from prepare45 import signal_features
from challenge45 import saved
from data45 import inputs as block,FOCUS,BLOCKS
from portable import predict
from confidence_noise import degrade,seed

DIR = ROOT/'vocalset'
ARCHIVE = DIR/'VocalSet11.zip'


def manifest():
    rows = []
    with zipfile.ZipFile(ARCHIVE) as archive:
        for path in archive.namelist():
            parts = path.split('/')
            if len(parts)!=5 or parts[0]!='FULL' or not path.endswith('.wav'):
                continue
            _,person,task,tech,file = parts
            if task not in ('scales','arpeggios') or tech not in ('straight','breathy'):
                continue
            match = re.search(r'_([aeiou])\.wav$',file)
            if match:
                rows.append(dict(person=person,task=task,tech=tech,vowel=match[1],path=path))
    data = pd.DataFrame(rows).sort_values('path')
    labels = ['person','task','vowel']
    # Drop ambiguous duplicates and incomplete pairs.
    data = data[~data.duplicated(labels+['tech'],keep=False)]
    data = data[data.groupby(labels).tech.transform('size')==2]
    return data.sort_values(labels+['tech']).reset_index(drop=True)


def worker(job):
    idx,path = job
    dest = DIR/'inputs'/f'{idx}.npz'
    if dest.exists():
        return idx
    with zipfile.ZipFile(ARCHIVE) as archive:
        x,sr = sf.read(io.BytesIO(archive.read(path)))
    if x.ndim==2:
        x = x.mean(1)
    x = resample(x,sr,44100)
    person = path.split('/')[1]
    result = []
    # Match the recording profile across techniques, redraw noise for each clip.
    for u in (x,degrade(x,'medium',seed(person)%4,person,path)):
        z = analyze(resample(u,44100),['weight','breath'])
        a = signal_features(u)
        result.append(dict(weight=z['weight'],breath=z['breath'],**a))
    save(dest,key=path,seconds=len(x)/44100,**{k:np.stack([v[k] for v in result]) for k in result[0]})
    return idx


def report():
    meta = manifest()
    rows = []
    for i,r in meta.iterrows():
        with np.load(DIR/'inputs'/f'{i}.npz') as raw:
            assert raw['key'].item()==r.path
            meta.loc[i,'seconds'] = raw['seconds'].item()
            rows.append({k:raw[k] for k in raw.files if k not in ('key','seconds')})
    data = {k:np.vstack([v[k] for v in rows]) for k in rows[0]}
    assert (meta.tech[::2]=='breathy').all()
    assert (meta.tech[1::2]=='straight').all()
    for key in ['person','task','vowel']:
        assert (meta[key].values[::2]==meta[key].values[1::2]).all()
    results = []
    for target in ['breath','weight']:
        values = predict(target,data[target])
        values.update(solo045=saved(block(data,BLOCKS),'solo-'+target).ravel(),
                      focused045=saved(block(data,FOCUS[target]),'focus-'+target).ravel())
        if target=='breath':
            values['fixed045'] = data['dsp'][:,3]
        for name,value in values.items():
            for mic in range(2):
                v = value[mic::2]
                diff = v[::2]-v[1::2]
                ok = diff>0
                who = meta.person.values[::2]
                person = pd.Series(ok).groupby(who).mean()
                spread = []
                for ix in meta.groupby(['person','task','tech']).indices.values():
                    for a,b in combinations(ix,2):
                        spread.append(abs(v[a]-v[b]))
                by_vowel = pd.Series(ok).groupby(meta.vowel.values[::2]).mean()
                record = dict(target=target,method=name,mic=mic,n=len(diff),positive=ok.sum(),
                              speakers=len(person),positive_majority=(person>.5).sum(),
                              min_vowel=by_vowel.min(),max_vowel=by_vowel.max(),
                              median_change=np.median(diff),median_vowel_delta=np.median(spread))
                if target=='weight':
                    record['flips'] = (np.digitize(v[::2],BANDS)!=np.digitize(v[1::2],BANDS)).sum()
                results.append(record)
    result = pd.DataFrame(results)
    result.to_csv(ROOT/'vocalset.csv',index=False)
    print(meta.seconds.describe().round(1))
    print(result.round(3).to_string(index=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=2)
    args = parser.parse_args()
    start = time.monotonic()
    work = list(enumerate(manifest().path))
    print(len(work),'recordings',flush=True)
    with ProcessPoolExecutor(args.workers) as pool:
        for i,k in enumerate(pool.map(worker,work),1):
            if i%20==0:
                print(i,round(time.monotonic()-start,1),flush=True)
    report()
