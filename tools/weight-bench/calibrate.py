"""One reference passage per device, evaluated on different performances."""
import numpy as np
from itertools import permutations
from acoustic import OUT, features
from trials import table, apply
from validate import selected

DEVICES = ["usb","relay","headset","cam"]


def take_names():
    return sorted(p.stem[:-4] for p in (OUT/"inputs").glob("*_usb.pcm"))


def estimate(x, weights):
    f = features(x,44100)
    if f.get("frames",0) < 8:
        return np.nan
    return sum(f[k]*v for k,v in weights.items())


def describe(label, rows):
    x = np.asarray(rows)
    print(label, len(x), np.round(np.percentile(x,[50,90,100]),2))


def test():
    weights = selected()
    names = take_names()
    data = apply(table("rainbow"),weights).set_index("rec_id").joint
    cube = np.array([[data[n+"_"+d] for d in DEVICES] for n in names])
    own = [i for i,n in enumerate(names) if n.startswith("owner_")]
    print("Joint dB, four-device range, median / 90th percentile / maximum")
    describe("uncalibrated owner",np.ptp(cube[own],axis=1))
    for duration in [4, 8, 15, 30, None]:
        refs = cube.copy()
        if duration:
            for i,n in enumerate(names):
                for j,d in enumerate(DEVICES):
                    x = np.memmap(OUT/"inputs"/(n+"_"+d+".pcm"),"<f8","r")
                    start = int(np.argmax(abs(x)>.08*abs(x).max()))
                    refs[i,j] = estimate(x[start:start+44100*duration], weights["joint"])
        assert np.isfinite(refs).all()
        def delta(i,j):
            # One reading through all four devices. Test a different performance.
            return np.ptp(cube[i]-refs[j])
        describe(f"{duration} s owner to owner", [delta(i,j) for i in own for j in own if i!=j])
        describe(f"{duration} s other to owner", [delta(i,j) for i in own for j in range(len(names)) if j not in own])
        # Stress test: reference delivery differs by device, e.g. inconsistent
        # practice attempts. These are deliberately different voice styles.
        crossed = [np.ptp(cube[i]-refs[list(order),range(4)]) for i in own
                   for order in permutations([j for j in own if j!=i],4)]
        describe(f"{duration} s mismatched owner styles", crossed)
    # Calibration using offset between simultaneous devices on a different singer.
    from trials import modes, microphone
    from acoustic import inventory
    v = apply(modes(inventory()), weights)
    v["off"] = v.joint-v.groupby("take_id").joint.transform("mean")
    dev = v[v.singer<4].groupby("device").off.median()
    test = v[v.singer==4].copy()
    test["corrected"] = test.joint-test.device.map(dev)
    print("VMD held out, mic absolute differences before/after other-singer offset")
    print(microphone(test, ["joint","corrected"]).abs().quantile([.50,.90]).round(2))


if __name__ == "__main__":
    test()
