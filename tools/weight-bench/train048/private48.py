"""Local-only independent channel comparisons. Neither the files nor target claims enter training."""
import numpy as np
# Same order as train042/pack_data.py and train046/devices46.py.
TT = ['owner_high_small_light','owner_high_small_light_breathy','owner_extrahigh_small_light',
      'owner_high_large_light','owner_high_large_heavy','owner_low_small_heavy','cisfem','cismale']
DEVICES = ['usb','relay','headset','cam']
from grid import OUT, ROOT, save
from acoustic import resample
from source47 import source
from inner48 import DIR


def capture():
    a,h,s,seconds = [],[],[],[]
    for i,take in enumerate(TT):
        with np.load(ROOT/f'private-check/{i}.npz') as raw:
            assert list(raw['conditions'])==DEVICES and str(raw['key'])==str(i)
            a.extend(raw['x'])
            h.extend(raw['reduced'])
        for mic in DEVICES:
            v = np.memmap(OUT/'inputs'/f'{take}_{mic}.pcm','<f8','r')
            s.append(source(np.ascontiguousarray(resample(v,44100),float))['vals'])
            seconds.append(len(v)/44100.)
        print(i,round(seconds[-1],2),flush=True)
    assert len(TT)==8 and len(DEVICES)==4
    save(DIR/'private.npz',a=a,h=h,s=s,seconds=seconds,devices=DEVICES,takes=TT)


if __name__=='__main__':
    capture()
