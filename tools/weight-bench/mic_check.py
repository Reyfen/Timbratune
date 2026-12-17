"""Calibration research, arrays only. No hardware capture or playback."""
from dataclasses import dataclass
import numpy as np
from scipy import signal

from acoustic import FS, CUTS, features, BANDS


def db(x):
    return 20*np.log10(np.maximum(x,1e-10))


def rms(x):
    return np.sqrt(np.mean(np.square(x)))


def probe():
    # Quiet logarithmic sweep with fades, two levels, time for room decay.
    t = np.arange(int(.72*FS))/FS
    sweep = signal.chirp(t,55,t[-1],6700,method="logarithmic")*signal.windows.tukey(len(t),.06)
    sweep *= .055
    pad = np.zeros(int(.36*FS))
    return np.concatenate([pad,sweep,pad,sweep*.5,pad]),sweep


def measure_probe(capture):
    """Estimate *combined* response. Never treat this as the microphone alone."""
    reference,sweep = probe()
    if len(capture)<len(reference) or not np.isfinite(capture).all():
        return None, "incomplete"
    if np.max(abs(capture))>=.998:
        return None, "clipped"
    length = len(sweep)
    first = abs(signal.correlate(capture,sweep,mode="valid",method="fft"))
    onset = int(first[:int(.85*FS)].argmax())
    if onset < .18*FS:
        return None, "timing"
    second = onset+length+int(.36*FS)
    if second+length>len(capture):
        return None, "incomplete"
    n = length+int(.15*FS)
    f = np.fft.rfftfreq(n,1/FS)
    def energy(x):
        p = abs(np.fft.rfft(x,n=n))**2
        return np.array([p[(f>=a)&(f<b)].sum() for a,b in zip(CUTS,CUTS[1:])])
    noise = energy(capture[:int(.18*FS)])*n/(.18*FS)
    base = energy(sweep)
    responses = []
    for pos,gain in [(onset,1.),(second,.5)]:
        x = capture[pos:pos+n]
        if db(rms(x)) < -70:
            return None, "inaudible"
        # Require a recognizable direct response as well as a low floor.
        similarity = abs(x[:length] @ sweep)/(np.linalg.norm(x[:length])*np.linalg.norm(sweep)+1e-15)
        if similarity < .12:
            return None, "no match"
        e = energy(x)
        if np.min(e/(noise+1e-16)) < 10:
            return None, "masked band"
        responses.append(10*np.log10(e/(gain**2*base)))
    if np.max(abs(responses[0]-responses[1]))>2:
        return None, "unstable"
    response = np.mean(responses,axis=0)
    if np.max(abs(np.diff(response))) > 16:
        return None, "frequency dropout"
    return response-np.median(response),"usable"


def correction(ref, now, *, same_output, same_setup):
    """Estimate relative band offsets only from comparable captures."""
    if ref is None or now is None or not same_output or not same_setup:
        return None
    diff = now-ref
    if diff.shape!=(len(BANDS),) or not np.isfinite(diff).all() or np.max(abs(diff))>18:
        return None
    return diff


@dataclass(frozen=True)
class LevelCheck:
    accepted: bool
    message: str
    seconds: float
    floor_db: float


def setup(room, fragments, *, skip=False):
    """Default voice check, no target vowel, note, duration per fragment or glide."""
    if skip:
        return None
    if len(room)<FS//3 or not np.isfinite(room).all():
        return LevelCheck(False,"Record a moment of quiet.",0,np.nan)
    floor = float(db(rms(room)))
    if floor>-26:
        return LevelCheck(False,"Find a quieter spot and try again.",0,floor)
    frames = 0
    for x in fragments:
        if len(x)<640 or not np.isfinite(x).all():
            continue
        if np.mean(abs(x)>.998)>.0005:
            return LevelCheck(False,"Move the mic back or reduce input gain.",frames*.02,floor)
        if db(rms(x))<max(floor+12,-56):
            continue
        frames += features(x,FS).get("frames",0)
    if frames<25:
        return LevelCheck(False,"Try a few more words or skip.",frames*.02,floor)
    return LevelCheck(True,"Mic level looks usable.",frames*.02,floor)


def score(row, weights, offset=None):
    if not all(name in row for name in weights.index):
        return np.nan
    vector = np.array([row[k] for k in BANDS])
    if offset is not None:
        vector -= offset
    return float(weights.reindex(BANDS,fill_value=0).to_numpy() @ vector)
