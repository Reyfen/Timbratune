"""Calibrate the change scale on separate speakers. Count false corrections as well as misses."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
from attempts import render
from acoustic import OUT, inventory, reading
from mic_check import measure_probe, correction, score
from virtual_mics import MICS, get_weights, playback


def changes(df,w):
    ref,_=measure_probe(playback("desktop","ref",0))
    offsets={k:correction(ref,measure_probe(playback("desktop",k,0))[0],
                          same_output=True,same_setup=True) for k in MICS}
    s=df.copy()
    s["value"]=[score(row,w,offsets[row["mic"]]) for row in s.to_dict("records")]
    start=s[s.case=="start"].set_index("person").value
    s=s[s.mic!="ref"].copy()
    s["change"]=s.person.map(start)-s.value
    return s.dropna(subset=["change"])


def report(dev,test):
    # Fit the sensor response through zero. No personal neutral point is learned.
    for case in ["repeat","different"]:
        train=dev[dev.case==case]
        hold=test[test.case==case]
        gain=(train.change@train.delta)/(train.delta@train.delta)
        error=train.change/gain - train.delta
        radius=np.quantile(abs(error),.90)
        print(case, "sensitivity",round(gain,3),"empirical margin",round(radius,2))
        for label,mean,margin in [("raw",hold.change,0),("rescaled",hold.change/gain,0),
                                  ("guarded",hold.change/gain,radius)]:
            # +8 or -8 test goal, with a 4 dB tolerance. A stricter warning
            # requires the whole uncertainty band to be past the goal window.
            aligned=mean*np.sign(hold.delta)
            print(label)
            for amount in (4,8,14):
                a=aligned[hold.delta.abs()==amount]
                print("  imposed",amount,"over",int((a>12+margin).sum()),"of",len(a),
                      "opposite goal detected",int((a>max(4,margin)).sum()))
            zero=mean[hold.delta==0]
            print("  unchanged, directional alerts",int((abs(zero)>max(4,margin)).sum()),"of",len(zero))


if __name__=="__main__":
    path=OUT/"attempts_dev.csv"
    if not path.exists():
        r=reading(inventory())
        r=r[r["style"]=="regular"].pivot(index="speaker_uid",columns="text_id",values="audio_path")
        jobs=[(int(i[-3:]),a,b) for i,a,b in r.itertuples(name=None) if 49<=int(i[-3:])<=70]
        with ProcessPoolExecutor(7) as ex:
            df=pd.DataFrame([row for group in ex.map(render,jobs) for row in group])
        df.to_csv(path,index=False)
    weights=get_weights()["wide"]
    report(changes(pd.read_csv(path),weights),changes(pd.read_csv(OUT/"attempts.csv"),weights))
