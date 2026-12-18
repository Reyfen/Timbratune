"""Remove an estimated pitch response from a difference only. No change to absolute scores."""
from functools import lru_cache
import numpy as np
from relative410 import ROOT,data,design,learn,mix,predict,development


@lru_cache(maxsize=4)
def slope(held=-1):
    d = development()
    x = np.concatenate([d['x'],d['pulse']],axis=-1)
    t = design(data('teacher')).reshape(3,2,7,2,616)
    choice = (ROOT/'relative.txt').read_text(encoding='utf-8')
    fit = learn(t[np.arange(3)!=held],x)
    p = mix(d['base'],predict(x,fit))[choice]
    shift = (x[:,3:5,0]-x[:,2:3,0])*12
    response = p[:,3:5]-p[:,2:3]
    return -np.sum(shift*response)/np.sum(shift**2)


def more(d,q,free,held=-1):
    # The reference here cancels out when subtracting two readings from one speaker.
    st = (d['x'][:,0]-np.log2(160))*12
    if held=='loo':
        slopes = np.repeat([slope(j) for j in range(3)],len(st)//3)
    else:
        slopes = slope(held)
    return dict(half=q+.5*slopes*st,full=q+slopes*st,openPair=q+.5*(free-d['base']))


if __name__=='__main__':
    print('All teachers then each held out',*[slope(j) for j in [-1,0,1,2]])
