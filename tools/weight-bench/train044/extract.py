"""Only public speech, public singing and EARS controls, with no audio playback."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import argparse
import sys
import time

import numpy as np
import pandas as pd
import soundfile as sf

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0,str(BASE))
from acoustic import OUT, resample
from confidence_noise import degrade, seed
from songs import clips
from timbre_features import extract, session, MODEL
from source_features import track, simplify, normalized
from train043.controls import jobs, controls, CASES

ROOT = OUT/'weight044'
CAM = None


def analyze(x, speech=False):
    global CAM
    v = np.ascontiguousarray(resample(x,44100),dtype=float)
    ft = track(v)
    result = simplify(v, ft)
    if speech:
        if CAM is None:
            assert MODEL.is_file()
            CAM = session()
        result['original_cam'] = extract(v,CAM)[:192]
        for label,y in normalized(v,ft):
            result[label+'_cam'] = extract(y,CAM)[:192]
            simple = simplify(y)
            result[label+'_source'] = np.r_[simple['reduced'],simple['detail']]
            result[label+'_f0'] = simple['frames']
    return result


def pack(entries, dest):
    values = {}
    for key in entries[0]:
        values[key] = np.stack([e[key] for e in entries])
        assert np.isfinite(values[key]).all()
    tmp = dest.with_suffix('.tmp')
    with tmp.open('wb') as out:
        np.savez(out,**values)
    tmp.replace(dest)


def process(task):
    name,index,payload = task
    out = ROOT/name
    out.mkdir(exist_ok=True,parents=True)
    file = out/f'{index}.npz'
    if file.exists():
        return name,index
    if name=='controls':
        entries = []
        for key,x in controls(index,payload):
            assert key==CASES[len(entries)]
            entries.append(analyze(x/max(1.,abs(x).max()/.93)))
    else:
        if name=='read':
            key = Path(payload).stem
            x,fs = sf.read(OUT/'libri'/Path(payload).name)
            rows = [(0,key,resample(x,fs,44100),seed(key)%4)]
        else:
            rows = sorted([(int(info['rec_id'].split('_')[0][2:]),info['rec_id'],x,None)
                           for info,x in clips(index)])
            assert [r[0] for r in rows]==list(range(22))
        entries = []
        for person,key,x,profile in rows:
            mic = person%4 if profile is None else profile
            for v in (x,degrade(x,'medium',mic,key,key)):
                entries.append(analyze(v, name=='read'))
    pack(entries,file)
    return name,index


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers', type=int, default=5)
    parser.add_argument('sets',nargs='*',default=['read','controls','sing'])
    args = parser.parse_args()
    start = time.monotonic()
    tasks = []
    if 'read' in args.sets:
        tasks += [('read',i,p) for i,p in enumerate(pd.read_csv(OUT/'vi.tsv',sep='\t').wav_path)]
    if 'controls' in args.sets:
        tasks += [('controls',i,p) for i,p in jobs()]
    if 'sing' in args.sets:
        tasks += [('sing',i,None) for i in range(1,7)]
    with ProcessPoolExecutor(args.workers) as pool:
        futures = {pool.submit(process,task):task[:2] for task in tasks}
        for i,future in enumerate(as_completed(futures),1):
            try:
                name,index = future.result()
            except Exception:
                print('Failed',futures[future],flush=True)
                raise
            if i%10==0 or name=='sing' or i==len(tasks):
                print(i,len(tasks),name,index,round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    main()
