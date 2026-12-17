"""Private file-only comparison for the prepared bench. No audio devices or uploads."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import os
import sys
from pipeline46 import environment

env = environment()
os.environ.update(env)
sys.path[:0] = env['PYTHONPATH'].split(os.pathsep)
import numpy as np
import soundfile as sf
from grid import BANDS,ROOT,BENCH
from acoustic import resample
from source_features import simplify
from channels import measure
from frozen46 import FILE,infer

ROUTES = ['general','limited bandwidth','simulated room','measured rooms']
LABELS = ['light','middle','heavy']


def read(path):
    if not path.is_file() or path.suffix.lower() not in ['.wav','.flac']:
        raise ValueError('Choose a local WAV or FLAC recording.')
    x,sr = sf.read(path,always_2d=True)
    if len(x)<sr or not np.isfinite(x).all():
        raise ValueError('The recording is too short or unreadable.')
    u = resample(x.mean(1),sr,44100)
    if abs(u).max()<1.e-6:
        raise ValueError('The recording has no usable signal.')
    return u


def analyze(waves):
    if len(waves)==1:
        with TemporaryDirectory(dir=ROOT) as folder:
            dest = Path(folder)/'take.npz'
            measure(dest,'take',['input'],waves)
            with np.load(dest) as raw:
                return infer(raw['x'],raw['reduced']),None
    import torch
    from teachers import RUN
    from audio46 import analyze as features
    from portable import predict
    sys.path.insert(0,str(BENCH/'train043'))
    import compare
    torch.set_num_threads(1)
    cam,large = compare.pack()
    records = [compare.measure(x,cam,large) for x in waves]
    scale = compare.setup(records,RUN)
    prior = compare.compare(*records,scale)
    z = np.stack([r['x'][:374] for r in records])
    signals = [np.ascontiguousarray(resample(x,44100),float) for x in waves]
    h = np.stack([simplify(v)['reduced'] for v in signals])
    rule = predict('weight',np.stack([features(v,['weight'])['weight'] for v in signals]))['rule']
    result = infer(z,h)
    change = result['pair'][1]-result['pair'][0]
    delta = .75*prior['assisted']+.25*change
    evidence = prior['advise'] and prior['assisted']*change>0 and delta*(rule[1]-rule[0])>0
    return result,(delta,evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('paths',nargs='+',type=Path)
    args = parser.parse_args()
    if len(args.paths)>2:
        parser.error('Choose one recording or a pair from the same person.')
    if not FILE.exists():
        parser.error('Prepare the local model with train046/frozen46.py on the research PC.')
    try:
        waves = [read(path) for path in args.paths]
        scores,pair = analyze(waves)
    except (OSError,ValueError,RuntimeError) as err:
        parser.error(str(err))
    print('Offline research only. Higher scores indicate a heavier impression on a 1 to 7 scale.')
    short = False
    for i,w in enumerate(waves):
        seconds = len(w)/44100
        a,b = scores['prior'][i],scores['selected'][i]
        j,k = np.digitize([a,b],BANDS)
        print(f'Take {i+1}    {seconds:.1f} s    0.4.4 refit {a:.2f} {LABELS[j]}'
              f'    0.4.6 {b:.2f} {LABELS[k]}    estimator trained on {ROUTES[scores["index"][i]]}')
        if j!=k:
            print('The models disagree on this range.')
        short |= seconds<10
    print('Light voices are often scored as middle. Avoid pushing further based on this reading alone.')
    if short:
        print('A take under 10 seconds has limited evidence.')
    if pair:
        delta,ok = pair
        if ok and not short:
            direction = 'heavier' if delta>0 else 'lighter'
            print(f'The second take may sound {direction}. The direction checks agree.')
        else:
            print('Direction uncertain. No practice recommendation.')


if __name__=='__main__':
    main()
