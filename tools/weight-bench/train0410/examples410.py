"""Independent, local replay of the public Berkeley DSFD examples. No playback."""
import numpy as np
import pandas as pd
import soundfile as sf
from tempfile import TemporaryDirectory
from pathlib import Path
from channels import measure,resample
from source_features import track
from source47 import source
from pulse49 import features
from time49 import predict
from replay49 import evaluate
from confidence_noise import degrade
from fetch410 import DEST
from freeze import verify

OUT = DEST.parent


def score(waves):
    with TemporaryDirectory(dir=OUT) as tmp:
        target = Path(tmp)/'data.npz'
        measure(target,'public',[f'v{j}' for j in range(len(waves))],waves)
        with np.load(target) as f:
            a,h,old = f['x'],f['reduced'],f['v032']
    signals = [np.ascontiguousarray(resample(v,44100),float) for v in waves]
    s = np.stack([source(v)['vals'] for v in signals])
    phase = np.stack([features(v) for v in signals])
    x = np.c_[a,h,s].astype(float)
    seconds = np.array([len(v)/44100 for v in waves])
    b = evaluate(predict(x),phase,x[:,0],seconds)[:,-1]
    return dict(x=x,base=b,old=old,seconds=seconds,phase=phase)


def run():
    verify()
    waves,labels,failures = [],[],[]
    for condition in ['low-low-low','low-low-high','med-med-low','high-high-low']:
        for j,text in enumerate(['aa','sent_1','sent_2']):
            v,sr = sf.read(DEST/condition/(text+'.wav'))
            assert sr==44100 and v.ndim==1
            key = 'dsfd-'+text
            # Reuse the virtual channel profile and noise seed for each paired text.
            variants = [('native',v)]+[(f'mic{m}',degrade(v,'medium',m,key,key)) for m in range(4)]
            for path,wave in variants:
                hz,_ = track(resample(wave,44100))
                if not ((hz>=70)&(hz<=600)).any():
                    failures.append([condition,text,path,'no periodic frames'])
                    continue
                waves.append(wave)
                labels.append((condition,text,path))
    pd.DataFrame(failures,columns=['setting','text','path','reason']).to_csv(OUT/'dsfd-missing.csv',index=False)
    data = score(waves)
    np.savez(OUT/'dsfd.npz',**data)
    rows = pd.DataFrame(labels,columns=['setting','text','path'])
    rows['seconds'] = data['seconds']
    rows['hz'] = 2**data['x'][:,0]
    rows['old'],rows['base'] = data['old'],data['base']
    rows.to_csv(OUT/'dsfd.csv',index=False)
    print(len(rows),rows.seconds.min(),rows.seconds.max())


if __name__=='__main__':
    run()
