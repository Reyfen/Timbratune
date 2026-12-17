"""Controlled degradation ladder for actual takes and held-out speech. No audio devices."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import subprocess
import numpy as np
import pandas as pd
import soundfile as sf
from scipy import signal
from acoustic import FS, OUT, DATA, inventory, resample
from confidence_data import samples, DEVICES, TAKES
from compare_attempts import matched, frames
from guard import train_guard
from vowels import linear_fit
from vowel_data import rows, shelf_audio
from virtual_mics import MICS, F
from itertools import combinations

LEVELS = {"clean": (0., None), "mild": (.33, 32), "medium": (.67, 20), "strong": (1., 10)}
RATE = 44100
PROFILES = ["thin", "bass", "dull", "presence"]


def seed(key):
    return int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "little")


def degrade(x, level, path, take, section):
    if level == "clean":
        return x
    scale, snr = LEVELS[level]
    # The same hardware curve and reflected path for paired takes. Perturb
    # low frequencies per take to model distance. Keep all draws across levels.
    color = np.array(MICS[PROFILES[path]], dtype=float)
    near = np.random.default_rng(seed(take)).uniform(-3., 8.)
    color += near / (1 + (np.array(F) / 300)**4)
    h = signal.firwin2(1025, [*F, RATE/2], 10**(scale*np.r_[color,color[-1]]/20), fs=RATE)
    y = signal.fftconvolve(x, h, mode="same")
    delay = [201, 358, 530, 681][path]
    y[delay:] += .36*scale*y[:-delay].copy()
    rng = np.random.default_rng(seed(section))
    noise = signal.lfilter([1], [1, -.92], rng.standard_normal(len(y)))
    y += noise * (np.linalg.norm(y) / np.linalg.norm(noise)) * 10**(-snr/20)
    return y / max(1., abs(y).max()/.93)


def stimuli(level):
    if level != "clean":
        for key, x in samples():
            take, mic, _ = key.rsplit("_", 2)
            yield key, degrade(x, level, DEVICES.index(mic), take, key)
    # Different readers from training. Keep the same utterance, room, noise
    # draw and position when changing the known high-frequency shelf.
    d = inventory().query("source=='ears' and style=='regular'")
    for r in d[d.text_id.isin(["sentences_22","sentences_23"])].itertuples():
        person = int(r.speaker_uid[-3:])
        if person <= 70:
            continue
        x, fs = sf.read(DATA/r.audio_path)
        x = resample(x, fs)[:4*FS]
        assert len(x) == FS*4
        task = r.text_id[-2:]
        key = f"p{person}_{task}"
        for tilt in ([0] if task == "22" else [-8, 0, 8]):
            y = resample(shelf_audio(x, key, tilt), FS, RATE)
            yield f"{key}_{tilt}", degrade(y, level, person%4, key, key)


def measure(level, w, reg):
    runner = OUT / "032/probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll"
    pool = {}
    with TemporaryDirectory(dir=OUT) as tmp:
        folder = Path(tmp)
        for key, x in stimuli(level):
            x.astype("<f8").tofile(folder / (key+".pcm"))
            z = resample(x, RATE)
            pool[key] = np.vstack([frames(part, w, reg) for part in np.split(z,2)])
        print(level, len(pool), "through .32", flush=True)
        subprocess.run(["dotnet", runner, tmp, tmp], cwd=runner.parent, check=True)
        app = {k: pd.read_csv(folder/(k+".csv")).legacy.mean() for k in pool}

    def values(a,b):
        return app[a]-app[b], matched(pool[a], pool[b])

    result = []
    for p in range(71,108):
        for tilt in [-8,0,8]:
            for ref in (["22"] if not tilt else ["22","23"]):
                result.append((level,p,ref=="23",tilt,*values(f"p{p}_23_{tilt}",f"p{p}_{ref}_0")))
    d = pd.DataFrame(result,columns=["level","person","same","tilt","release","matched"])
    d.to_csv(OUT/f"control_{level}.csv",index=False)
    if level=="clean":
        return
    result=[]
    for a,b in combinations(TAKES,2):
        for mic in DEVICES:
            for i in range(8):
                result.append((a,b,mic,i,*values(f"{a}_{mic}_{i}",f"{b}_{mic}_{i}")))
    pd.DataFrame(result,columns=["a","b","mic","section","release","matched"]).to_csv(
        OUT/f"degraded_{level}.csv",index=False)


if __name__=="__main__":
    w=linear_fit()[0]
    reg=train_guard(rows("jumps"),w)
    for label in LEVELS:
        if not (OUT/f"control_{label}.csv").exists() or (label!="clean" and not (OUT/f"degraded_{label}.csv").exists()):
            measure(label,w,reg)
