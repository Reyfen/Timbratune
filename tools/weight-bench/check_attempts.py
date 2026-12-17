"""Exercise common failure modes on private fixtures without playing or copying audio."""
from pathlib import Path
from collections import Counter
import hashlib
import io
import soundfile as sf
import numpy as np
from run import git, ENGINES, OUT
from compare_attempts import comparison, compare_files, audio, frames, matched, feedback, decide, FS, resample
from vowel_data import shelf_audio,rows
from guard import train_guard
from vowels import compare, transform, learn
from voice_frames import analyze


def owner(i):
    folder=Path(git("rev-parse","--path-format=absolute","--git-common-dir"))/"lfs/objects"
    ref=ENGINES["040"]
    digest=git("show",f"{ref}:tests/Reyfen.Timbratune.Core.Tests/Fixtures/owner_take{i}.wav").split("sha256:")[1].split()[0]
    wav=folder/digest[:2]/digest[2:4]/digest
    assert hashlib.sha256(wav.read_bytes()).hexdigest()==digest
    return audio(wav)


def test():
    model=learn()
    weights=model[0]["linear"]
    guard=train_guard(rows("jumps"),weights)
    outcomes=[]
    for p in sorted((OUT/"inputs").glob("*_usb.pcm")):
        x=resample(np.fromfile(p,"<f8"),44100)
        start=np.argmax(abs(x)>.08*abs(x).max())
        x=x[start:start+4*FS]
        x*=.08/max(abs(x))
        def report(y):
            return comparison(x,y,weights,guard,same_input=True)["status"]
        assert report(x)=="uncertain"
        assert report(x*.2)=="uncertain"
        assert report(np.zeros_like(x))=="need_more_speech"
        assert report(x[:400])=="need_more_speech"
        assert report(np.r_[x[:2*FS],np.zeros(2*FS)])=="need_more_speech"
        assert report(np.clip(x*150,-1,1))=="clipping"
        assert report(np.clip(x,-.03,.03))=="clipping"
        assert report(np.full_like(x,np.nan))=="invalid_samples"
        assert comparison(x,x,weights,guard,same_input=False)["status"]=="check_microphone_change"
        alt=shelf_audio(x,p.name,8)
        f,g=frames(x,weights,guard),frames(alt,weights,guard)
        assert abs(matched(f,g)+matched(g,f))<1e-10
        raw={}
        for i,v in enumerate([x,alt]):
            t,z=analyze(v,FS)
            raw[i]=np.column_stack([t,z])
        ref=transform(raw,model)
        assert abs(matched(f,g)-compare(ref[0],ref[1])[-1])<1e-8
        down=shelf_audio(x,p.name,-8)
        for before,after,sign in [(alt,down,"decrease"),(down,alt,"increase")]:
            status=report(np.r_[before[:2*FS],after[2*FS:]])
            outcomes.append(status.endswith(sign))
            assert status.endswith(sign) or status.startswith("uncertain") or status in {"need_more_speech","insufficient_sound_overlap"}
    assert len(outcomes)==16 and any(outcomes)
    assert decide(12,-10,-10)=="recent_decrease"
    assert decide(-12,10,10)=="recent_increase"
    assert decide(12,10,-10)=="uncertain_after_adjustment"
    assert decide(12,0,10)=="uncertain"
    assert "lower" in feedback(dict(status="uncertain",pitch_change_semitones=-5))
    assert "higher" in feedback(dict(status="uncertain",pitch_change_semitones=5))
    # Exercise the actual file path with PCM16 data, including clipping on only one channel.
    def wav(src):
        buf=io.BytesIO()
        sf.write(buf,src,FS,format="WAV",subtype="PCM_16")
        buf.seek(0)
        return buf
    bad=np.column_stack([x,np.clip(x,-.03,.03)])
    assert compare_files(wav(x),wav(bad),same_input=True)["status"]=="clipping"
    assert compare_files(wav(x),wav(x),same_input=True)["status"]=="uncertain"
    print("Passed gain, missing input, silence, pause, clipping, route, swap and bench parity checks.")
    print("Known spectral reversal, right direction",sum(outcomes),"of",len(outcomes))
    states=Counter()
    for i,ends in [(24,[8,12,16,20,24,32,40,48]),(25,[8,12,16,20,24,28,32])]:
        x=owner(i)
        for t in ends:
            result=comparison(x[:4*FS],x[(t-4)*FS:t*FS],weights,guard,same_input=True)
            states[result["status"]]+=1
    print("Unlabelled fixture windows",dict(states))


if __name__=="__main__":
    test()
