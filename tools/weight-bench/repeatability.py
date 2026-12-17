"""How often would a change of passage section or device reverse an apparent difference?"""
from itertools import combinations
import numpy as np
from acoustic import FS, OUT, resample
from calibrate import DEVICES,take_names
from guard import train_guard
from vowels import linear_fit
from vowel_data import rows
from compare_attempts import matched,frames,decide,inspect
from overlap import mismatch, comparable


def sections(take,mic,w,reg):
    x=np.memmap(OUT/"inputs"/(take+"_"+mic+".pcm"),"<f8","r")
    start=np.argmax(abs(x)>.08*abs(x).max())
    chunks=[]
    for i in range(8):
        y=x[start+44100*4*i:start+44100*4*(i+1)]
        if len(y)<4*44100 or inspect(y,44100):
            chunks.append(None)
            continue
        z=resample(y,44100)
        f=np.vstack([frames(part,w,reg) for part in np.split(z,2)])
        chunks.append(f if len(f)>=8 else None)
    return chunks


def score(a,b):
    if a is None or b is None:
        return np.nan,0
    d=matched(a,b)
    _,rel,absolute=mismatch(a[:,1:-2],b[:,1:-2])
    if not comparable(rel,absolute):
        return d,0
    extra=np.median(a[:,-1])-np.median(b[:,-1])
    alert=decide(d,d,extra).startswith("consistent_")
    return d,np.sign(d) if alert else 0


def main():
    w=linear_fit()[0]
    reg=train_guard(rows("jumps"),w)
    names=[k for k in take_names() if k.startswith("owner_")]
    data={(k,m):sections(k,m,w,reg) for k in names for m in DEVICES}
    def grid(a,b,offset=0):
        return np.array([[score(data[a,m][i],data[b,m][(i+offset)%8])
                          for i in range(8)] for m in DEVICES])
    results=np.stack([grid(a,b) for a,b in combinations(names,2)])
    print("Six performances, 15 comparisons, four devices, eight four-second sections.")
    print("Same index is approximately the same place in the passage. Reading speed varies.")
    print("Available",np.isfinite(results[...,0]).sum(),"of",results[...,0].size)
    print("Alerts",int(np.count_nonzero(results[...,1])))
    def report(g):
        raw=g[...,0]
        vote=g[...,1]
        multi=(vote!=0).sum(axis=-1)>=2
        flip=(vote.max(axis=-1)>0)&(vote.min(axis=-1)<0)
        valid=np.isfinite(raw).all(axis=-1)
        reversal=(raw.max(axis=-1)>0)&(raw.min(axis=-1)<0)
        print("Raw reversals",reversal.sum(),"of",valid.sum(),
              "opposing alerts",flip.sum(),"of",multi.sum(),"with >=2 alerts out of",multi.size)
    print("Across passage sections within a microphone")
    report(results)
    print("Across devices for the same pair of sections")
    report(results.swapaxes(1,2))
    controls=np.stack([grid(a,a,3) for a in names])
    print("Different sections of one performance. Unfiltered alerts",
          np.count_nonzero(controls[...,1]),"of",np.isfinite(controls[...,0]).sum())
    for a,b in [("high_large_heavy","high_large_light"),
                ("high_small_light_breathy","high_small_light"),
                ("low_small_heavy","high_small_light")]:
        g=grid("owner_"+a,"owner_"+b)
        print(a,"minus",b,"median dB by mic",np.round(np.nanmedian(g[...,0],axis=1),2),
              "positive",int((g[...,1]>0).sum()),"negative",int((g[...,1]<0).sum()))


if __name__=="__main__":
    main()
