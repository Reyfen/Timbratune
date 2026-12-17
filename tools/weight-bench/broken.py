"""Counterfactual trial with brief disrupted speech, simultaneous F0 and size changes."""
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from acoustic import FS, OUT, inventory, reading
from attempts import render
from voice_frames import analyze


def extract(x):
    t,z=analyze(x,FS)
    return dict(audio=np.column_stack([t,z]).astype("f"))


def one(job):
    batch=render(job,extract)
    return {f"{r['person']}_{r['case']}_{r['mic']}_{r.get('direction',0)}_{r['delta']}":r["audio"]
            for r in batch}


if __name__=="__main__":
    r=reading(inventory())
    refs=r[r["style"]=="regular"].pivot(index="speaker_uid",columns="text_id",values="audio_path")
    jobs=[(int(i[-3:]),a,b) for i,a,b in refs.itertuples(name=None)]
    with ProcessPoolExecutor(6) as pool:
        for name,group in [("stress_test",[j for j in jobs if j[0]>48]),
                           ("stress_train",[j for j in jobs if j[0]<=48])]:
            dest=OUT/f"vf_{name}.npz"
            if dest.exists():
                continue
            data={k:z for batch in pool.map(one,group) for k,z in batch.items()}
            np.savez(dest,**data)
            print(name,len(data),flush=True)
