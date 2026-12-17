"""Ask whether more conservative synthetic checks select more reliable human judgements."""
from itertools import combinations
import numpy as np
from compare_attempts import matched, decide, comparison, inspect
from acoustic import FS, OUT, resample
from vowels import linear_fit,PROJ
from guard import train_guard,apply_guard
from vowel_data import rows
from songs import labels
from trials import inventory,modes
from controls import variants
from overlap import mismatch,comparable


def judgments(raw,d,groups,col,w,reg):
    adj=apply_guard(raw,w,reg)
    def take(z):
        if len(z)>180:
            return z[np.linspace(0,len(z)-1,180).astype(int)]
        return z
    data={k:take(np.column_stack([x[:,1:14]@w,x[:,1:14]@PROJ])) for k,x in raw.items()}
    freq={}
    for _,q in d.groupby(groups):
        for i,j in combinations(q.index,2):
            a,b=d.at[i,"rec_id"],d.at[j,"rec_id"]
            gap=d.at[i,col]-d.at[j,col]
            plain=matched(data[a],data[b])
            if abs(gap)<=1e-6 or not np.isfinite(plain):
                continue
            aux=np.median(adj[a])-np.median(adj[b])
            label=decide(plain,plain,aux)
            _,rel,absolute=mismatch(data[a][:,1:],data[b][:,1:])
            both=label.startswith("consistent_")
            for tag,ok in [("plain",True),("second",True),
                           ("both",both),("overlap",both and comparable(rel,absolute))]:
                if ok:
                    good=(aux if tag=="second" else plain)*gap>0
                    freq.setdefault(tag,[]).append((d.at[i,"singer"],good))
    for tag,items in freq.items():
        print(tag,"emitted",len(items),"from",len(set(p for p,_ in items)),"people",
              "agree",sum(v for _,v in items),round(np.mean([v for _,v in items]),3))


def audio(w,reg):
    by_variant={}
    for p in sorted((OUT/"inputs").glob("*_usb.pcm")):
        x=np.fromfile(p,"<f8")
        i=np.argmax(abs(x)>.08*abs(x).max())
        x=x[i:i+4*44100]
        ref=resample(x,44100)
        for tag,y in variants(x):
            test=resample(y,44100)
            error=inspect(y,44100)
            out=dict(status=error) if error else comparison(ref,test,w,reg,same_input=True)
            by_variant.setdefault(tag,[]).append(out)
    print("Paired nuisance checks. Last two seconds against four-second clean reference")
    for tag,group in by_variant.items():
        labels=[x["status"] for x in group]
        latest=[x["latest_db"] for x in group if "latest_db" in x]
        print(tag,len(group),"alerts",sum("crease" in s for s in labels),
              "clipping",labels.count("clipping"),
              "latest median",round(np.median(latest),2) if latest else "n/a")


if __name__=="__main__":
    w=linear_fit()[0]
    reg=train_guard(rows("jumps"),w)
    print("Full-song descriptors. Same thresholds applied out of domain as a stress test.")
    judgments(rows("songs"),labels(),["singer"],"thick",w,reg)
    print("Same instruction. Expert metal proxy.")
    d=modes(inventory()).query("device=='behringer_b5'").dropna(subset=["tier"])
    judgments(rows("sing"),d,["singer","vowel","note","nominal_mode"],"tier",w,reg)
    audio(w,reg)
