"""Research-only summaries for paired voice-quality experiments."""
import os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from math import gcd

import numpy as np
import pandas as pd
import soundfile as sf
from scipy import signal
from run import OUT, ROOT
from contrast import contrast

DATA = Path(os.environ.get("VOICE_DATA", ROOT.parent / "Voice-Analyzer-Dataset" / "data"))
FS = 16000
CUTS = [75, 250, 400, 600, 800, 1050, 1350, 1700, 2100, 2550, 3050, 3650, 4450, 5500]
BANDS = [f"b{lo}" for lo in CUTS[:-1]]


def resample(x, fs, target=FS):
    if fs == target:
        return x
    g = gcd(target, fs)
    return signal.resample_poly(x, target//g, fs//g)


def features(x, fs):
    x = resample(x, fs)
    if len(x) < 640:
        return {}
    frames = np.lib.stride_tricks.sliding_window_view(x, 640)[::320]
    p = abs(np.fft.rfft(frames*np.hanning(640)))**2
    f = np.fft.rfftfreq(640, 1/FS)
    # Downweight the lowest harmonics for gating, but retain them for F0.
    ac = np.fft.irfft(p * np.clip(f / 450, 0, 1)**2 * (f <= 4000))
    lags = np.arange(30, 230)
    # Prefer earlier repetitions. Undo part of the window autocorrelation loss.
    corr = ac[:, lags] / np.maximum(ac[:, :1], 1e-20)
    weighted = corr * (1 + 3*(lags / 640)**2)
    lag = lags[np.argmax(weighted, axis=1)]
    strength = weighted.max(axis=1)
    speech = p[:, (f >= 400) & (f < 3500)].sum(axis=1)
    good = (strength > .5) & (speech > np.percentile(speech, 95)*.003)
    result = dict(coverage=good.mean(), frames=good.sum())
    if good.sum() < 8:
        return result
    p = p[good]
    hz = FS/lag[good]
    def db(e):
        return 10*np.log10(np.maximum(e, 1e-20))
    def band(lo, hi):
        return p[:, (f >= lo) & (f < hi)].sum(axis=1)
    total = db(band(400, 4000))
    for name, lo, hi in zip(BANDS, CUTS, CUTS[1:]):
        result[name] = np.median(db(band(lo, hi))-total)
    result.update(hz=np.median(hz), strength=np.median(strength[good]),
                  middle=np.median(db(band(500, 1500))-db(band(2000, 3500))),
                  broad=np.median(db(band(400, 1350))-db(band(1500, 3500))),
                  alpha=np.median(db(band(75, 1000))-db(band(1000, 5000))),
                  upper=np.median(db(band(1200, 2000))-db(band(2400, 4000))))
    return result


def read_one(pair):
    key, path = pair
    if path.suffix == ".pcm":
        x, fs = np.fromfile(path, "<f8"), 44100
    else:
        x, fs = sf.read(path)
    return dict(rec_id=key, original=contrast(resample(x, fs, 44100)), **features(x, fs))


def cache(group, paths):
    dest = OUT / (group + ".csv")
    if dest.exists():
        return pd.read_csv(dest)
    with ProcessPoolExecutor(8) as pool:
        frame = pd.DataFrame(pool.map(read_one, paths, chunksize=12))
    frame.to_csv(dest, index=False)
    print(group, len(frame), frame.hz.count(), flush=True)
    return frame


def inventory():
    return pd.read_csv(DATA / "recordings.csv", low_memory=False)


def singing(meta):
    labels = pd.read_csv(DATA / "labels/categories.csv").pivot(
        index="rec_id", columns="label_type", values="value")
    v = meta[meta.source == "vmd"].join(labels, on="rec_id")
    v["note"] = v.nominal_f0_hz.astype(float)
    v["vowel"] = v.rec_id.str.split("_").str[3]
    return v[v.note <= 500]


def reading(meta):
    return meta[(meta.source == "ears") & (
        ((meta.text_id == "rainbow_01") & meta["style"].isin(["regular", "highpitch", "lowpitch", "loud"])) |
        ((meta.text_id == "rainbow_02") & (meta["style"] == "regular")))]


if __name__ == "__main__":
    meta = inventory()
    for name, sub in [("singing", singing(meta)), ("reading", reading(meta)),
                      ("clinical", meta[meta.source == "pvqd"])]:
        cache(name, [(r.rec_id, DATA/r.audio_path) for r in sub.itertuples()])
    cache("rainbow", [(p.stem, p) for p in sorted(OUT.glob("*/*.pcm"))])
