"""Compare nuisance sensitivity with sensitivity to an actual change in spectral slope."""
from functools import lru_cache
import numpy as np
from contrast import contrast
from run import ENGINES, OUT

FS = 44100
MICS = ["usb", "relay", "headset", "cam"]


def bandwidth(f, pitch):
    # Same Hawks & Miller coefficients as research/py/weight_size.py
    lo = [165.327516, -.673636734, .00180874446, -4.52201682e-6, 7.49514e-9, -4.70219241e-12]
    hi = [15.8146139, .0810159009, -9.79728215e-5, 5.28725064e-8, -1.07099364e-11, 7.91528509e-16]
    poly = np.polynomial.polynomial.polyval
    return (1 + (pitch-132)/352) * np.where(f < 500, poly(f, lo), poly(f, hi))


def correction(freq, formants, widths):
    r = np.exp(-np.pi*widths/FS)
    def den(x):
        return 1+r*r-2*r*np.cos(2*np.pi*x/FS)
    return (10*np.log10(den(formants)**2 / (den(formants+freq)*den(formants-freq)))).sum(axis=0)


@lru_cache(None)
def fixed_grid(stem):
    folder = "controls" if "." in stem else "inputs"
    x = np.memmap(OUT / folder / (stem + ".pcm"), "<f8", "r")
    return contrast(x)


def scores(path):
    t, f0, *rest = np.loadtxt(path, delimiter=",", skiprows=1, ndmin=2).T
    f = np.array(rest[:3])
    h1, a3, k, legacy = rest[6:]
    b = bandwidth(f, f0)
    hm = h1-a3-correction(f0, f, b)+correction(k*f0, f, b)
    return np.array([legacy.mean(), np.median(legacy), hm.mean(), fixed_grid(path.stem)])


def report(label):
    data = {p.stem: scores(p) for p in sorted((OUT/label/"rows").glob("*.csv"))}
    names = sorted(n[:-4] for n in data if n.endswith("_usb"))
    assert len(names) == 8
    print(label, "columns: app mean, app median, Hawks-Miller mean, fixed bands")
    cube = np.array([[data[n+"_"+m] for m in MICS] for n in names])
    assert np.isfinite(cube).all()
    for n, row in zip(names, cube):
        print(n, "app", row[:, 0], "bands", row[:, 3])
    print("median mic range", np.median(np.ptp(cube, axis=1), axis=0))
    print("max mic range", np.ptp(cube, axis=1).max(axis=0))
    pair = cube[names.index("owner_high_large_heavy")] - cube[names.index("owner_high_large_light")]
    print("heavy minus light by device", MICS)
    print(pair)
    for variant in ["gain", "bass", "rolloff", "clip", "puff", "burst", "h1", "oq70", "tilt"]:
        keys = [n.split(".")[0] for n in data if n.endswith("."+variant)]
        assert len(keys) == 8
        base = ".oq45" if variant == "oq70" else ".clean"
        delta = np.array([data[n+"."+variant]-data[n+base] for n in keys])
        assert np.isfinite(delta).all()
        print(variant, "median absolute", np.median(abs(delta), axis=0), "max", abs(delta).max(axis=0))
        if variant == "gain":
            assert abs(delta).max() < .01
        if variant == "h1":
            assert abs(delta[:, -1]).max() < .01
        if variant == "tilt":
            assert np.median(delta[:, -1]) > 6 and delta[:, -1].min() > 0
    return cube


if __name__ == "__main__":
    np.set_printoptions(precision=2, suppress=True)
    for version in ENGINES:
        report(version)
