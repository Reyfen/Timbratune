"""Generate a private, offline weight listening experiment from owner fixtures only."""
import base64
import io
import json
from pathlib import Path
import numpy as np
import pyworld
from scipy.signal.windows import tukey
import soundfile as sf

from acoustic import FS, OUT, resample
from external import probe
from trials import apply, table
from validate import selected

HERE = Path(__file__).parent
STYLES = ["high_large_light","high_large_heavy","high_small_light",
          "high_small_light_breathy","extrahigh_small_light","low_small_heavy"]


def source(style, device, start):
    path = OUT/"inputs"/f"owner_{STYLES[style]}_{device}.pcm"
    x = np.memmap(path,"<f8","r")
    i = int(np.argmax(abs(x)>.08*abs(x).max())) + round(start*44100)
    return resample(x[i:i+3*44100],44100)


def match_pitch(x):
    f0, t = pyworld.dio(x, FS, f0_floor=70, f0_ceil=500)
    f0 = pyworld.stonemask(x, f0, t, FS)
    s = pyworld.cheaptrick(x, f0, t, FS, f0_floor=70)
    n = pyworld.d4c(x, f0, t, FS, fft_size=2*(s.shape[1]-1))
    return pyworld.synthesize(f0*(205/np.median(f0[f0>0])), s, n, FS)[:len(x)]


def balanced(x):
    x = x*tukey(len(x),.035)
    # Match the 80th percentile of short-time RMS. This is not a loudness model.
    rms = np.sqrt((x.reshape(-1,320)**2).mean(axis=1))
    return x/np.percentile(rms,80)


def encoded(x):
    buf = io.BytesIO()
    sf.write(buf,x,FS,format="WAV",subtype="PCM_16")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def prepare():
    trials = []
    clips = {}
    def add(kind, a, b):
        a,b = balanced(a), balanced(b)
        level = min(.085, .9/max(abs(a).max(), abs(b).max()))
        i = len(trials)
        keys = [f"clip{i:02d}{suffix}" for suffix in "xy"]
        for k, x in zip(keys,[a,b]):
            clips[k] = np.round(x*level*32768)/32768
        trials.append(dict(kind=kind, keys=keys))

    for a,b,start in [(0,1,0),(0,1,11),(2,3,0),(2,3,12),(0,2,0),(4,2,0)]:
        x,y = source(a,"usb",start),source(b,"usb",start)
        add("natural", x,y)
        add("matched",match_pitch(x),match_pitch(y))
    for style,mic in [(1,"cam"),(2,"relay"),(5,"headset")]:
        add("microphone", source(style,"usb",0),source(style,mic,0))
    x = source(3,"usb",5)
    add("identical",x,x)
    return clips,trials


if __name__ == "__main__":
    clips,trials = prepare()
    import hashlib
    digest = hashlib.sha256(b"".join(x.tobytes() for x in clips.values())).hexdigest()[:12]
    name = "listen_"+digest
    probe(name, ((dict(rec_id=k),resample(x,FS,44100)) for k,x in clips.items()))
    rows = apply(table(name),selected()).set_index("rec_id")
    for t in trials:
        a,b = t["keys"]
        d = rows.loc[a]-rows.loc[b]
        # Positive difference here means the first sample is predicted heavier.
        t["app"] = d.legacy
        t["newScore"] = -d.joint
        if t["kind"] == "matched":
            print("Matched pair: measured pitch Hz", rows.loc[[a,b],"app_hz"].round(1).tolist())
    raw = json.dumps(dict(id=digest, trials=trials, audio={k:encoded(x) for k,x in clips.items()}),
                     allow_nan=False)
    template = (HERE/"listening.html.in").read_text(encoding="utf-8")
    (OUT/"listen.html").write_text(template.replace("/*DATA*/",raw),encoding="utf-8")
