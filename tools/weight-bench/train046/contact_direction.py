"""Test the frozen EGG estimators on unseen changes in speech and singing."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import time
import numpy as np
import pandas as pd
import soundfile as sf
from grid import ROOT,save
from pulses import transform
from teachers_fetch import DIR
from teachers import STEPS,CHANGES,changes
from acoustic import resample
from confidence_noise import degrade
from accuracy import design
from songs import clips

STORE = ROOT/'contact-transfer'


def source(task):
    if task==0:
        i = 0
        for person in range(1,4):
            for text in ['hit','key']:
                for step in STEPS:
                    key = f'{person:03d}/{step}/{text}.wav'
                    x,sr = sf.read(DIR/key,always_2d=True)
                    yield i,key,resample(x.mean(1),sr,44100),person-1
                    i += 1
    else:
        for info,x in clips(task):
            key = info['rec_id']
            person = int(key.split('_')[0][2:])
            yield person*6+task-1,key,x,person%4


def prepare(task):
    path = STORE/f'{task}.npz'
    if path.exists():
        return task
    values = []
    for i,key,x,mic in source(task):
        for j,u in enumerate([x,degrade(x,'medium',mic,key,key)]):
            z = transform(u)
            values.append((2*i+j,z))
    save(path,ids=np.concatenate([np.full(len(z['tab']),ix) for ix,z in values]),
         **{k:np.vstack([z[k] for ix,z in values]) for k in ['tab','wave']})
    return task


def join(tasks):
    items = []
    for i in tasks:
        with np.load(STORE/f'{i}.npz') as raw:
            items.append({k:raw[k] for k in raw.files})
    return {k:np.concatenate([z[k] for z in items]) for k in items[0]}


def evaluate():
    import torch
    from contactnet import ContactNet,KINDS
    torch.set_num_threads(1)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.13)
    cols = []
    for source_name in ['teachers','songs']:
        data = join([0] if source_name=='teachers' else range(1,7))
        ids = data['ids']
        n = len(np.bincount(ids))
        assert n==(84 if source_name=='teachers' else 264) and np.bincount(ids).min()>0
        wave = torch.as_tensor(data['wave'],device=device,dtype=torch.float32)
        scores = {}
        for source in ['ptdb','avid','both']:
            for kind in KINDS:
                name = source+'-'+kind
                p = []
                for number in range(46600,46603):
                    with np.load(ROOT/f'contact-models/{name}-{number}.npz') as raw:
                        net = ContactNet(kind)
                        net.load_state_dict({k:torch.as_tensor(raw[k]) for k in net.state_dict()})
                        net.to(device).eval()
                        x = ((data['tab']-raw['mu'])/raw['sd']).clip(-5,5)
                        x = torch.as_tensor(x,device=device,dtype=torch.float32)
                        with torch.inference_mode():
                            z = torch.cat([net(a,b) for a,b in zip(x.split(512),wave.split(512))])
                        v = z.cpu().numpy()*raw['scale']+raw['offset']
                        out = np.zeros((n,2))
                        np.add.at(out,ids,v)
                        p.append(out/np.bincount(ids)[:,None])
                scores[name] = np.mean(p,0)
        save(STORE/f'{source_name}.npz',**scores)
        if source_name=='teachers':
            gap = (np.tile(CHANGES,6)=='weight').astype(float)
            base = np.load(ROOT/'teachers.npz')['assisted_pair']
        else:
            d = design()
            gap = d.gap.to_numpy()
            a = (6*d.person+d.song1-1).to_numpy()
            b = (6*d.person+d.song2-1).to_numpy()
            base = np.load(ROOT/'song-transfer.npz')['acoustic_all_blend']
        valid = abs(gap)>1.e-6
        large = abs(gap)>=1.
        for model,v in scores.items():
            for j,label in enumerate(['c35','c50']):
                u = v[:,j].reshape(-1,2)
                diff = changes(u) if source_name=='teachers' else u[a]-u[b]
                for mic in range(2):
                    h = diff[:,mic]
                    right = h*gap>0
                    active = (base[:,mic]*h>0)&(abs(base[:,mic])>=.2)
                    cols.append(dict(corpus=source_name,model=model,threshold=label,mic=mic,n=valid.sum(),
                                     correct=(right&valid).sum(),large=large.sum(),reversed=(~right&large).sum(),
                                     issued=(active&valid).sum(),agreed_correct=(right&active&valid).sum(),
                                     issued_other=(active&~valid).sum()))
    result = pd.DataFrame(cols)
    result.to_csv(ROOT/'contactnet-direction.csv',index=False)
    print(result.query("threshold=='c35' and model.str.startswith('both')").to_string(index=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare-only',action='store_true')
    args = parser.parse_args()
    start = time.monotonic()
    with ProcessPoolExecutor(2) as pool:
        for task in pool.map(prepare,range(7)):
            print(task,round(time.monotonic()-start,1),flush=True)
    if not args.prepare_only:
        evaluate()
