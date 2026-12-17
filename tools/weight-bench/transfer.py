"""More demanding transfer test: remove both an entire singer and an entire mic."""
import numpy as np
import pandas as pd
from trials import table, split, apply, solve, MID, modes, pairs, pitch
from acoustic import inventory


def transfer():
    v = modes(inventory())
    w = split(table("shifted"), 1, 48)
    results = []
    cols = ["original", "alpha", "joint"]
    for singer, device in sorted(set(zip(v.singer,v.device))):
        training = v[(v.singer!=singer) & (v.device!=device)]
        test = v[v.singer==singer]
        b = pd.Series(solve(training,w,MID,15,3,10),index=MID)
        test = apply(test, {"joint": b/b.clip(lower=0).sum()})
        single = test[test.device==device]
        # Score the same takes on the held-out mic against the remaining mics.
        x = single.set_index("take_id")[cols]
        y = test[test.device!=device].groupby("take_id")[cols].median()
        diff = (x-y).dropna()
        matched = pairs(single,cols)
        adjacent = pd.concat([pairs(single,cols,0,1), pairs(single,cols,1,2)])
        octave = pitch(single,cols)
        for c in cols:
            results.append(dict(singer=singer, device=device, score=c, n=len(matched),
                                big=(matched[c]>0).mean(), small=(adjacent[c]>0).mean(),
                                gap=matched[c].median(), mic=diff[c].abs().median(),
                                octave=octave[c].abs().median()))
    d = pd.DataFrame(results)
    print("New singer and microphone, one model per held-out combination")
    print(d[d.score=="joint"].round(3).to_string(index=False))
    print("Macro averages (equal weight per held-out combination)")
    print(d.groupby("score")[["big","small","gap","mic","octave"]].mean().round(3))
    print("Macro averages by singer")
    print(d.groupby(["singer","score"])[["big","small","gap","mic","octave"]].mean().round(3))


if __name__ == "__main__":
    transfer()
