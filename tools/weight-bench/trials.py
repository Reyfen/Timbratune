"""Paired training with a held-out singer, evaluation in units of matched mode change."""
import numpy as np
import pandas as pd

from acoustic import BANDS, OUT, inventory, singing, reading

TIERS = {"neutral": 0, "curbing": 1, "overdrive": 2, "edge": 2}
FIXED = ["original", "alpha", "middle", "broad", "upper"]
MATCH = ["speaker_uid", "device", "vowel", "note"]
# Avoid the lowest band and the top of the spectrum. No estimated F0 in this score.
MID = BANDS[2:-1]


def table(name):
    return pd.read_csv(OUT / (name+".csv"))


def modes(meta):
    v = singing(meta).merge(table("singing"), on="rec_id")
    v["tier"] = v.perceived_mode.map(TIERS)
    v["singer"] = v.speaker_uid.str[-1].astype(int)
    return v


def pairs(v, cols, a=0, b=2):
    # Average repeats before joining. Never pair two different notes or devices.
    s = v.groupby(MATCH+["tier"])[cols].mean()
    return (s.xs(a, level="tier") - s.xs(b, level="tier")).dropna()


def microphone(v, cols):
    # One row per simultaneous pair, without pooling different performances.
    dev = v.pivot(index="take_id", columns="device", values=cols)
    devices = sorted(v.device.unique())
    return pd.concat([(dev.xs(d, axis=1, level=1) - dev.xs(e, axis=1, level=1)).dropna()
                      for i,d in enumerate(devices) for e in devices[:i]])


def pitch(v, cols):
    # Same singer, mode, mic and vowel, one octave apart.
    keys = ["speaker_uid", "device", "vowel", "perceived_mode", "semitone"]
    x = v[v.tier.notna()].copy()
    x["semitone"] = np.rint(12*np.log2(x.note/440))
    s = x.groupby(keys)[cols].mean()
    index = s.index.to_frame(index=False)
    index["semitone"] += 12
    hi = s.reindex(pd.MultiIndex.from_frame(index))
    hi.index = s.index
    return (s-hi).dropna()


def shifts(w, cols):
    return pd.concat([w[w["shift"] == x].set_index("speaker")[cols] -
                      w[w["shift"] == 0].set_index("speaker")[cols] for x in (-5, 5)]).dropna()


def split(w, lo, hi):
    return w[w.speaker.str[-3:].astype(int).between(lo, hi)]


def solve(v, w, cols, mic=0, octave=0, world=0, ridge=5):
    # Least squares: unit change for neutral -> full, zero for nuisance pairs.
    # Centre band weights so a common dB offset cancels exactly.
    pos = pairs(v, cols).to_numpy()
    projection = np.eye(len(cols)) - 1/len(cols)
    loss = pos.T@pos/len(pos) + ridge*np.eye(len(cols))
    for diffs, weight in [(microphone(v, cols), mic), (pitch(v, cols), octave),
                          (shifts(w, cols), world)]:
        x = diffs.to_numpy()
        loss += weight*(x.T@x/len(x))
    return projection@np.linalg.solve(projection@loss@projection + np.eye(len(cols))/len(cols),
                                      projection@pos.mean(0))


def fit(v, w):
    models = {}
    for name, cols, penalties in [
        ("raw", BANDS, (0, 0, 0)), ("mid", MID, (0, 0, 0)),
        ("mic", MID, (15, 0, 0)), ("pitch", MID, (0, 3, 10)),
        ("joint", MID, (15, 3, 10)), ("strong", MID, (60, 10, 40)),
        ("wide", BANDS, (15, 3, 10))]:
        models[name] = pd.Series(solve(v, w, cols, *penalties), index=cols)
    return models


def apply(d, models):
    d = d.copy()
    for name, weights in models.items():
        d[name] = d[weights.index].to_numpy() @ weights.to_numpy()
    return d


def metrics(v, w, cols):
    base = pairs(v, cols)
    summary = pd.DataFrame(index=cols)
    scale = base.median()
    summary["pairs"] = len(base)
    summary["gap"] = scale
    summary["correct"] = (base>0).mean()
    summary["0-1"] = (pairs(v, cols, 0, 1)>0).mean()
    summary["1-2"] = (pairs(v, cols, 1, 2)>0).mean()
    for key, x in [("mic", microphone(v, cols)), ("oct", pitch(v, cols)), ("world", shifts(w, cols))]:
        summary[key] = x.abs().median()/scale.abs()
        summary[key+"90"] = x.abs().quantile(.90)/scale.abs()
    return summary


if __name__ == "__main__":
    v = modes(inventory())
    w = table("shifted")
    models = fit(v[v.singer <= 2], split(w, 1, 48))
    print("Development only, singer 3 and EARS 49-70")
    print(metrics(apply(v[v.singer == 3], models), apply(split(w, 49, 70), models),
                  FIXED+list(models)).round(3).to_string())
    print(pd.DataFrame(models).round(3).to_string())
