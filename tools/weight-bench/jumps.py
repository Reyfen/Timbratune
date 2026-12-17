"""Cross the direction of pitch, envelope scale and added tilt in short spoken attempts."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
import numpy as np
import pyworld
from acoustic import FS, OUT, inventory
from attempts import envelope
from broken import extract


def render(job):
    person, *files = job
    rng = np.random.default_rng(person+111)
    samples = {}
    for idx, path in enumerate(files):
        f,t,s,a = envelope(path)
        # 2 s chunks of independently spoken sentences, pitch never supplied to evaluator.
        f,t,s,a = (x[t<2.] for x in (f,t,s,a))
        freq = np.linspace(0,FS/2,s.shape[1])
        half = rng.uniform(1350,2350)
        shelf = 1/(1+(half/np.maximum(freq,1))**4)
        scale = 1.18 if person>48 else 1.21
        jump = 16 if person>48 else 12
        cases = product([-jump,0,jump],[-1,0,1],[-8,0,8]) if idx==2 else [(0,0,0)]
        for st,size,db in cases:
            pitch = np.where(f>0,np.clip(f*2**(st/12),75,460),0)
            warp = np.array([np.interp(freq/scale**size,freq,row) for row in s])
            y = pyworld.synthesize(pitch,warp*10**(db*shelf/10),a,FS)[:2*FS]
            samples[f"{person}_{idx}_{st}_{size}_{db}"] = extract(y)["audio"]
    return samples


if __name__=="__main__":
    d = inventory().query("source=='ears' and style=='regular'")
    refs = d.pivot(index="speaker_uid",columns="text_id",values="audio_path")
    jobs = []
    for person,row in refs.iterrows():
        i = int(person[-3:])
        nums = [1,2,15] if i<=48 else [22,23,24]
        jobs.append((i,*(row[f"sentences_{j:02d}"] for j in nums)))
    dest = OUT/"vf_jumps.npz"
    if not dest.exists():
        with ProcessPoolExecutor(5) as pool:
            data = {k:v for batch in pool.map(render,jobs) for k,v in batch.items()}
        np.savez(dest,**data)
        print(len(data),"excerpts")
