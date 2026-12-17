"""Laryngograph check on PTDB-TUG. Reserve 8/20 people, both sexes, for transfer."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import pandas as pd
import soundfile as sf
from scipy.stats import spearmanr
from sklearn.ensemble import ExtraTreesRegressor
from acoustic import DATA, OUT, inventory
from voice_frames import analyze, contact, COLUMNS


def person(job):
    who,records=job
    labels=pd.read_csv(DATA/"labels/f0_tracks"/(who+".csv")).groupby("rec_id")
    parts=[]
    total=0
    for key,path in records:
        x,fs=sf.read(DATA/path)
        y,rate=sf.read((DATA/path).with_suffix(".lar.wav"))
        times,rows=analyze(x,fs)
        if not len(times):
            continue
        total+=len(times)
        ref=labels.get_group(key)
        hz=np.interp(times,ref.t_s,ref.f0_hz)
        good,c35,c50,span,jump=contact(y,rate,times,hz)
        # Match the pulse train used for the EGG windows to acoustic pitch.
        good &= abs(np.log2(np.maximum(1,hz)/(200*2**rows[:,-1])))<.08
        df=pd.DataFrame(rows,columns=COLUMNS)
        df["c35"],df["c50"]=c35,c50
        df["span"],df["jump"],df["time"]=span,jump,times
        df["speaker"],df["key"]=who,key
        parts.append(df[good])
    return pd.concat(parts),total


def dataset():
    dest=OUT/"contact_quality.csv"
    if not dest.exists():
        r=inventory().query("source=='ptdb'")
        jobs=[]
        for who,x in r.groupby("speaker_uid"):
            # Spread the sample across the inventory including the common sa1 and sa2 sentences.
            rows=x.iloc[np.linspace(0,len(x)-1,47).astype(int)]
            jobs.append((who,list(zip(rows.rec_id,rows.audio_path))))
        with ProcessPoolExecutor(6) as pool:
            result=list(pool.map(person,jobs))
        print("Input microphone frames",sum(x[1] for x in result))
        pd.concat(x[0] for x in result).to_csv(dest,index=False)
    return pd.read_csv(dest)


def fit(df,cols=COLUMNS):
    train=df[df.speaker.str[-2:].astype(int)<=6]
    return ExtraTreesRegressor(n_estimators=40,min_samples_leaf=40,max_features=.65,
                               random_state=225,n_jobs=4).fit(train[cols].to_numpy(),train.c35)


def by_person(d,cols):
    def compare(x):
        return [spearmanr(x[k],x.c35).statistic for k in cols]
    a=pd.DataFrame([compare(x) for _,x in d.groupby("speaker")],index=sorted(d.speaker.unique()),columns=cols)
    print(a.round(3).to_string())
    print("median",a.median().round(3).to_dict())


if __name__=="__main__":
    d=dataset()
    test=d[d.speaker.str[-2:].astype(int)>6].copy()
    print("Retained",len(d),"frames",d.key.nunique(),"files. Held out",len(test),"frames")
    test["all"]=fit(d).predict(test[COLUMNS].to_numpy())
    no_pitch=COLUMNS[:-1]
    test["without_pitch"]=fit(d,no_pitch).predict(test[no_pitch].to_numpy())
    print("Within-speaker frame Spearman vs 35% contact proxy")
    by_person(test,["c50","log_pitch","h12","h24","without_pitch","all"])
    # Remove predictable F0 differences and ask if local changes remain.
    test["bin"]=np.rint(12*test.log_pitch)
    cols=["c35","h12","all"]
    centered=test[cols]-test.groupby(["speaker","bin"])[cols].transform("mean")
    print("Within speaker and semitone")
    by_person(centered.assign(speaker=test.speaker),["h12","all"])
    print("Per sentence, only those with >=20 retained frames")
    pooled=test.groupby(["speaker","key"]).filter(lambda x:len(x)>=20).groupby(["speaker","key"])[cols].median().reset_index()
    print("Sentences",len(pooled))
    by_person(pooled,["h12","all"])
