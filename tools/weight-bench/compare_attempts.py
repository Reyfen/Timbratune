"""Offline research comparison of two WAVs. No playback and no voice target."""
import argparse
import json
import numpy as np
import soundfile as sf
from scipy.spatial.distance import cdist
from acoustic import FS, resample
from voice_frames import analyze
from guard import train_guard, features
from vowel_data import rows
from overlap import mismatch, comparable
from vowels import linear_fit, PROJ

# Development-set 90th percentiles for 2+2 s vs 2+2 s and 2 s vs 2+2 s.
FULL, RECENT = 4.46, 5.41
# Conditional second check for large independent pitch and size shifts (gate_test.py).
SUPPORT = 6.837


def frames(x,weights,guard):
    t,z=analyze(x,FS)
    bands=z[:,:len(weights)]
    shift=bands@weights
    correction=guard.predict(features(np.column_stack([t,z]))) if len(z) else np.empty(0)
    return np.column_stack([shift,bands@PROJ,z[:,-1],shift-correction])


def matched(a,b):
    if min(len(a),len(b))<8:
        return np.nan
    d=cdist(a[:,1:1+len(PROJ)],b[:,1:1+len(PROJ)],"sqeuclidean")
    def nearest(x,y,m):
        cutoff=np.quantile(m.min(axis=1),.67)
        ok=m.min(axis=1)<=cutoff
        return np.median((x[:,0]-y[m.argmin(axis=1),0])[ok])
    return float((nearest(a,b,d)-nearest(b,a,d.T))*.5)


def decide(full,recent,support):
    # The latest burst supplies direction. The longer comparison reports whether
    # it agrees. Never hold the earlier conclusion when new evidence is weak.
    if not np.isfinite([recent,full,support]).all():
        return "need_more_speech"
    if abs(recent)<=RECENT:
        return "uncertain"
    if support*np.sign(recent)<=SUPPORT:
        return "uncertain_after_adjustment"
    if abs(full)>FULL and full*recent>0:
        return "consistent_increase" if recent>0 else "consistent_decrease"
    return "recent_increase" if recent>0 else "recent_decrease"


def inspect(x,rate=FS):
    if not np.isfinite(x).all():
        return "invalid_samples"
    if len(x)<rate:
        return "need_more_speech"
    if np.mean(abs(x)>=.998)>.0005:
        return "clipping"
    # A limiter or gain change after saturation can leave repeated plateaus
    # below full scale. Check three equal samples near a peak before resampling.
    peak=np.max(abs(x))
    if peak>1e-3:
        flat=abs(np.diff(x))<=peak*1e-7
        top=abs(x[1:-1])>=.95*peak
        if np.count_nonzero(flat[:-1]&flat[1:]&top)>max(4,len(x)*.0001):
            return "clipping"
    return None


def comparison(reference,attempt,weights,guard,*,same_input):
    if not same_input:
        return dict(status="check_microphone_change")
    if error:=inspect(reference[-4*FS:]) or inspect(attempt[-4*FS:]):
        return dict(status=error)
    # Anchor the newest window at the current end. No voiced frames in a pause
    # means no direction, even when the previous burst had a strong score.
    def blocks(x):
        return frames(x[-4*FS:-2*FS],weights,guard),frames(x[-2*FS:],weights,guard)
    ref=np.vstack(blocks(reference))
    first,last=blocks(attempt)
    full=np.vstack([first,last])
    if len(ref)<8 or len(last)<8:
        return dict(status="need_more_speech")
    pitch=12*(np.median(last[:,-2])-np.median(ref[:,-2]))
    info=dict(pitch_change_semitones=round(float(pitch),2),
              reference_frames=len(ref),recent_frames=len(last))
    _,rel,absolute=mismatch(last[:,1:-2],ref[:,1:-2])
    if not comparable(rel,absolute):
        return dict(status="insufficient_sound_overlap",**info)
    a,b=matched(full,ref),matched(last,ref)
    support=float(np.median(last[:,-1])-np.median(ref[:,-1]))
    state=decide(a,b,support)
    if (len(first)<8 or len(reference)<4*FS or len(attempt)<4*FS
            or matched(first,ref)*np.sign(b)<=RECENT):
        state=state.replace("consistent_","recent_")
    return dict(status=state,contrast_db=round(a,2),latest_db=round(b,2),
                adjusted_db=round(support,2),**info)


def audio(path):
    x,fs=sf.read(path,always_2d=True)
    return resample(x.mean(axis=1),fs)


def compare_files(reference,attempt,*,same_input):
    if not same_input:
        return dict(status="check_microphone_change")
    clips=[]
    for path in [reference,attempt]:
        with sf.SoundFile(path) as src:
            rate=src.samplerate
            src.seek(max(0,len(src)-4*rate))
            samples=src.read(always_2d=True)
        for channel in samples.T:
            if error:=inspect(channel,rate):
                return dict(status=error)
        clips.append(resample(samples.mean(axis=1),rate))
    weights=linear_fit()[0]
    guard=train_guard(rows("jumps"),weights)
    return comparison(*clips,weights,guard,same_input=True)


def feedback(result):
    """Keep uncertainty actionable without prescribing a vocal technique."""
    state=result["status"]
    advice={
        "check_microphone_change":"Compare two attempts on the same microphone and settings.",
        "clipping":"The recording may be distorted. Try moving back a little or lowering input gain.",
        "invalid_samples":"The audio contains invalid samples. Check the recording.",
        "need_more_speech":"There is too little recent voiced speech. A few short words are enough to try again.",
        "insufficient_sound_overlap":"The sounds differ too much to compare weight. Try the same few words in both attempts.",
        "uncertain":"Weight is unclear. Try the same short phrase again at a comfortable pitch.",
        "uncertain_after_adjustment":"The change could be mixed up with pitch or resonance. Weight is unclear.",
    }
    if state in advice:
        message=advice[state]
    else:
        change="more" if state.endswith("increase") else "less"
        message=f"The latest words have {change} upper-frequency energy. Perceived weight is still unverified."
    pitch=result.get("pitch_change_semitones")
    if pitch is not None and abs(pitch)>=1:
        direction="higher" if pitch>0 else "lower"
        message=f"Estimated pitch is {abs(pitch):.1f} semitones {direction}. "+message
    return message


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference")
    p.add_argument("attempt")
    p.add_argument("--same-input",action="store_true",help="Recordings made with the same input and settings")
    args=p.parse_args()
    result=compare_files(args.reference,args.attempt,same_input=args.same_input)
    result["feedback"]=feedback(result)
    print(json.dumps(result,indent=2,allow_nan=False))
