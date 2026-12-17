"""Generate a silent offline viewer of aggregate virtual trial outcomes."""
import json
from pathlib import Path
import numpy as np
from virtual_mics import MICS, playback, get_weights
from mic_check import measure_probe, correction, score
from trials import table


def experiment():
    w=get_weights()["wide"]
    offsets={}
    for speaker in ("desktop","phone"):
        ref,_=measure_probe(playback(speaker,"ref",0))
        offsets[speaker]={}
        for mic in MICS:
            now,_=measure_probe(playback(speaker,mic,0))
            diff=correction(ref,now,same_output=True,same_setup=True)
            assert diff is not None
            offsets[speaker][mic]=float(diff @ w.to_numpy())
    df=table("attempts")
    baseline={r["person"]:score(r,w) for r in df[df.case=="start"].to_dict("records")}
    results={}
    for case in ("repeat","different"):
        for direction in [-1,1]:
            for delta in [-14,-8,-4,0,4,8,14]:
                data=df[(df.case==case)&(df.direction==direction)&(df.delta==delta)]
                for mode in ("same","skip","desktop","phone"):
                    s=data[(data.mic=="ref")==(mode=="same")]
                    change=[]
                    for row in s.to_dict("records"):
                        value=baseline[row["person"]]-score(row,w)
                        if mode in offsets:
                            value+=offsets[mode][row["mic"]]
                        if np.isfinite(value):
                            change.append(value)
                    assert len(s)==37
                    a=np.array(change)
                    results[f"{case}/{direction}/{delta}/{mode}"]=dict(
                        down=int((a<=-4).sum()),up=int((a>=4).sum()),reported=len(change),
                        median=round(float(np.median(a)),2),
                        p10=round(float(np.percentile(a,10)),2),p90=round(float(np.percentile(a,90)),2))
    return results


if __name__=="__main__":
    results=experiment()
    assert len(results)==112
    template=Path(__file__).with_name("virtual.html.in").read_text(encoding="utf-8")
    (Path(__file__).with_name("virtual.html")).write_text(
        template.replace("/*DATA*/",json.dumps(results,separators=(",",":"))),encoding="utf-8")
    print("Aggregated",len(results),"scenarios")
