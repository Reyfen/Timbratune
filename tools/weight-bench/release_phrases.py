"""Replay the four-second cross-text challenge through the unmodified saved-card engine."""
import numpy as np
import pandas as pd
import soundfile as sf
from acoustic import FS,DATA,inventory,resample
from external import probe
from trials import table
from vowel_data import shelf_audio


def challenge():
    d=inventory()
    e=d[(d.source=="ears")&(d["style"]=="regular")]
    subset=e[e.text_id.isin([f"sentences_{i}" for i in range(16,22)]) &
             (e.speaker_uid.str[-3:].astype(int)>48)]
    for row in subset.itertuples():
        x,fs=sf.read(DATA/row.audio_path)
        x=resample(x,fs)[:8*FS]
        for tilt in (0,-8,8):
            y=shelf_audio(x,row.rec_id,tilt)[:4*FS]
            yield dict(rec_id=f"{row.rec_id}_{tilt}"),resample(y,FS,44100)


def score_version(version):
    name="phrase4" if version=="032" else "phrase4_"+version
    probe(name,challenge(),version)
    score=table(name).set_index("rec_id").legacy
    rows=[]
    for key,v in score.items():
        who=int(key.split("_")[1][1:])
        stem,num,style,tilt=key.rsplit("_",3)
        reference=score[f"{stem}_{16+(int(num)-15)%6}_{style}_0"]
        rows.append((who,int(tilt),reference-v))
    d=pd.DataFrame(rows,columns=["who","tilt","delta"]).dropna()
    dev=d[(d.who<=70)&(d.tilt==0)]
    hold=d[d.who>70]
    gate=dev.delta.abs().quantile(.90)
    stable=hold[hold.tilt==0].delta.abs()
    change=hold[hold.tilt!=0]
    aligned=change.delta*np.sign(change.tilt)
    print(version,"raw, decreasing H1-A3 for increased treble. Counts",len(stable),len(aligned))
    print("Gate / drift / response / unchanged alerts / correct / wrong",np.round([
        gate,stable.median(),aligned.median(),(stable>gate).mean(),(aligned>gate).mean(),
        (aligned< -gate).mean()],3))


def thickness():
    from itertools import combinations
    from songs import labels,corpus
    from same_voice import evaluate
    d=labels()
    for version in ["032","040"]:
        scores=corpus(version).set_index("rec_id")
        d["v"+version]=d.rec_id.map(scores.legacy)
        if version=="032":
            d["hz"]=d.rec_id.map(scores.app_hz)
    pairs=[]
    for person,g in d.groupby("singer"):
        for a,b in combinations(g.itertuples(),2):
            if abs(a.thick-b.thick)>1e-6:
                pairs.append((person,a.thick-b.thick,a.v032-b.v032,a.v040-b.v040,
                              abs(12*np.log2(a.hz/b.hz))))
    df=pd.DataFrame(pairs,columns=["who","gap","v032","v040","st"]).dropna()
    for desc,q in [("all",df),("near in pitch",df[df.st<=1]),("further apart",df[df.st>1])]:
        evaluate(q,["v032","v040"],desc)
    print("Different ordering",int((df.v032*df.v040<0).sum()),"of",len(df))


if __name__=="__main__":
    for version in ["032","040"]:
        score_version(version)
    thickness()
