"""Report locked tests without treating recording devices as independent participants."""
import numpy as np
import pandas as pd
from acoustic import DATA, OUT, reading, inventory
from trials import modes, pairs, table, apply, fit, split, metrics, shifts, pitch, microphone

COLS = ["legacy", "original", "alpha", "joint"]


def selected():
    v, w = modes(inventory()), table("shifted")
    model = fit(v[v.singer <= 2], split(w, 1, 48))["joint"]
    # Express score in dB contrast, positive weights sum to 1, negatives to -1.
    return {"joint": model/model.clip(lower=0).sum()}


def same_note(model):
    v = modes(inventory())
    v = apply(v[v.singer == 4].merge(table("fourth")), model)
    w = apply(split(table("shifted"), 71, 999), model)
    print("S4 & EARS held out", len(v), len(w)//3)
    print(metrics(v, w, COLS).round(3).to_string())
    gap = pairs(v, COLS)
    print("same-note neutral minus full, independent vowel/notes", len(gap.groupby(["vowel","note"])))
    print("positive fractions by mic")
    print((gap > 0).groupby("device").mean().round(3))
    print("octave pairs", len(pitch(v, COLS)), "mic pairs", len(microphone(v, COLS)))
    print("absolute dB movement across paired inputs (median, 90th pct)")
    for title, d in [("mic", microphone(v, COLS)), ("octave", pitch(v, COLS)),
                     ("shift", shifts(w, COLS))]:
        print(title, d.abs().quantile([.50, .90]).round(2).to_string())
    print("released formula labels lower values as light; negative gaps disagree with this")


def speech(model):
    cols = COLS+["app_hz"]
    t = apply(table("toyama"), model)
    print("Toyama usable of", len(t), t[cols].count().to_dict())
    s = t.set_index(["speaker","task","level","quality"])[cols]
    for weaker, stronger in [("ModalV","TenseV"), ("BreathyV","ModalV")]:
        d = (s.xs(weaker,level="quality")-s.xs(stronger,level="quality")).dropna()
        ratios = s.xs(weaker,level="quality").app_hz/s.xs(stronger,level="quality").app_hz
        print(weaker, "minus", stronger)
        for label, z in [("all",d), ("within one semitone", d.loc[abs(12*np.log2(ratios.loc[d.index]))<=1]),
                         ("story", d[d.index.get_level_values("task")=="kitakaze"])]:
            v = z.groupby("speaker").mean()
            print(label, len(z), len(v), "frac positive", (z>0).mean().round(3).to_numpy(),
                  "median", z.median().round(2).to_numpy(), "positive speakers", (v>0).sum().to_numpy())

    c = apply(table("clinical"), model)
    ratings = pd.read_csv(DATA/"labels/ratings.csv")
    c = c.join(ratings.groupby(["rec_id","scale"]).value.mean().unstack(), on="rec_id")
    print("clinical Spearman", c.joint.count())
    print(c[COLS[1:]+["hz","cape_v_breathiness","cape_v_strain","cape_v_roughness"]]
          .corr(method="spearman").iloc[:4,4:].round(3))
    r = apply(reading(inventory()).merge(table("reading")), model)
    r = r[r.speaker_uid.str[-3:].astype(int)>70]
    r = r.set_index(["speaker_uid","text_id","style"])[COLS[1:]+["hz"]]
    standard = r.xs(("rainbow_01","regular"),level=("text_id","style"))
    print("natural style shift minus regular median dB and estimated Hz",len(standard))
    for task, style in [("rainbow_01",a) for a in ["highpitch","lowpitch","loud"]]+[("rainbow_02","regular")]:
        diff = r.xs((task,style),level=("text_id","style"))-standard
        print(task,style,diff.median().round(2).to_numpy(),"abs",diff.abs().median().round(2).to_numpy())


def owner(model):
    d = apply(table("rainbow"), model)
    d["legacy"] = [pd.read_csv(OUT/"032/rows"/(key+".csv")).legacy.mean() for key in d.rec_id]
    d = d.set_index("rec_id")[COLS]
    names = [s[:-4] for s in d.index if s.endswith("_usb")]
    cube = np.array([[d.loc[n+"_"+m] for m in ["usb","relay","headset","cam"]] for n in names])
    print("Rainbow, median / max mic range")
    spread = np.ptp(cube,axis=1)
    print(np.median(spread,axis=0).round(2), spread.max(axis=0).round(2))
    print("leave one performance out, median device offset calibration (median / max)")
    residual = np.array([row - np.median(np.delete(cube,i,axis=0),axis=0) for i,row in enumerate(cube)])
    spread = np.ptp(residual,axis=1)
    print(np.median(spread,axis=0).round(2), spread.max(axis=0).round(2))
    print("owner large pair light minus heavy", (cube[names.index("owner_high_large_light")] -
                                                  cube[names.index("owner_high_large_heavy")]).round(2))
    for variant in ["gain","bass","rolloff","clip","puff","burst","h1","oq70","tilt"]:
        delta = np.array([d.loc[k]-d.loc[k.split(".")[0]+(".oq45" if variant=="oq70" else ".clean")]
                          for k in d.index if k.endswith("."+variant)])
        print(variant,np.median(abs(delta),axis=0).round(2),abs(delta).max(axis=0).round(2))


if __name__ == "__main__":
    m = selected()
    print("Scores",COLS)
    print(m["joint"].round(5).to_string())
    same_note(m)
    speech(m)
    owner(m)
