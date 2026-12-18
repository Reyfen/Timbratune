"""The original 80 configurations. Every family receives all four approved curves.
Selected reference families additionally get separate heads and a full light × heavy grid.
"""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import time
import numpy as np
from panel47 import OUT,inputs,jobs,SETTINGS,SEPARATE,features

# (model, feature view, sample weighting, regularisation or training steps, pairing or hidden width)
def configs():
    for rule in ['ordinary','density','duration']:
        yield 'k','a',rule,{}
        yield 'n','h',rule,{}
    for view in ['compact','stable','s','sh','aq','ah']:
        for rule in ['ordinary','density']:
            for kind in ['k','n']:
                yield kind,view,rule,{}
    for view in ['h','stable','sh']:
        for aux in ['pitch','tract','both','mic']:
            for amount in [.35,1.4]:
                yield 'n',view,'density',dict(aux=aux,amount=amount)
    for view in ['a','sh','stable']:
        for reg in [.3,.75,3.,6.]:
            yield 'k',view,'density',dict(reg=reg)
    for view in ['h','sh']:
        for size in [16,64]:
            for steps in [30,90]:
                yield 'n',view,'density',dict(size=size,steps=steps)
    for view in ['a','h','stable']:
        for pair in [0.,8.]:
            yield 'k',view,'density',dict(pair=pair)


def name(config):
    kind,view,rule,params = config
    return '-'.join([kind,view,rule,*[k+str(v) for k,v in params.items()]])


PANEL = {name(item):item for item in configs()}
assert len(PANEL)==80
DEEP = ['k-a-ordinary','n-h-ordinary','k-a-density','n-h-density',
        'k-stable-density','n-stable-density','k-sh-density','n-sh-density']
MODEL = OUT/'models'
STATE = {}


def train(key,device='cuda'):
    kind,view,rule,params = PANEL[key]
    dest = MODEL/(key+'.npz')
    settings = SEPARATE if key in DEEP else SETTINGS
    if dest.exists():
        with np.load(dest) as f:
            assert np.array_equal(f['settings'],settings)
        return key,'cached'
    clock = time.monotonic()
    if 'base' not in STATE:
        STATE['base'] = inputs(False)
        STATE['jobs'] = list(jobs(STATE['base']))
    base = STATE['base']
    if view not in ['a','h'] and 's' not in base:
        base['s'] = inputs(True)['s']
    x = features(view,base,base.get('s'))
    if kind=='k':
        from convex47 import run
    else:
        from net47 import run
    print('Start',key,len(settings),'objectives',flush=True)
    bundle,snap = run(x,base,STATE['jobs'],settings,rule,device,**params)
    bundle.save(dest,snap)
    seconds = time.monotonic()-clock
    return key,round(seconds,2)


def main():
    parser = ArgumentParser()
    parser.add_argument('kind',choices=['k','n'])
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--device',default='cuda')
    parser.add_argument('--only',nargs='+')
    opts = parser.parse_args()
    keys = [k for k in PANEL if k.startswith(opts.kind+'-') and (not opts.only or k in opts.only)]
    assert keys
    # Dispatch CPU work from several configurations before the more expensive specialist grids.
    keys.sort(key=lambda k:(k in DEEP and not k.endswith('ordinary'),list(PANEL).index(k)))
    start = time.monotonic()
    MODEL.mkdir(exist_ok=True,parents=True)
    print(opts.kind,len(keys),'families',flush=True)
    if opts.kind=='k':
        from concurrent.futures import as_completed
        with ProcessPoolExecutor(opts.workers) as pool:
            tasks = [pool.submit(train,key) for key in keys]
            for i,future in enumerate(as_completed(tasks)):
                print(i+1,'of',len(keys),'finished',*future.result(),round(time.monotonic()-start,1),flush=True)
    else:
        import torch
        torch.set_num_threads(1)
        if opts.device=='cuda':
            assert torch.cuda.is_available()
            print(torch.cuda.get_device_name(0))
        for i,key in enumerate(keys):
            print(i+1,'of',len(keys),'finished',*train(key,opts.device),round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    main()
