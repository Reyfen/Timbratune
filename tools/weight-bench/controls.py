"""Paired negative controls and a known spectral change, through the full engine."""
import subprocess
import numpy as np
from scipy import signal
from run import OUT, ENGINES

FS = 44100


def variants(x):
    yield "clean", x
    yield "gain", x * 0.25
    # Zero-phase response, +9 dB at DC, +4.5 dB at 250 Hz.
    f = np.fft.rfftfreq(len(x), 1 / FS)
    yield "bass", np.fft.irfft(np.fft.rfft(x) * 10**(0.45 / (1 + (f / 250)**4)), len(x))
    yield "rolloff", signal.sosfilt(signal.butter(3, 220, "highpass", fs=FS, output="sos"), x)
    yield "clip", np.clip(x, -0.3*max(abs(x)), 0.3*max(abs(x)))
    # Positive control: attenuate the upper harmonics, including the F3 region.
    yield "tilt", np.fft.irfft(np.fft.rfft(x) * 10**(-0.4 * np.clip((f-1000)/1000, 0, 1)), len(x))
    rng = np.random.default_rng(42)
    for name, band in [("puff", (30, 140)), ("burst", (1800, 5000))]:
        y = x.copy()
        for start in range(FS // 4, len(x) - FS // 20, FS // 2):
            z = signal.sosfilt(signal.butter(3, band, "bandpass", fs=FS, output="sos"),
                               rng.standard_normal(FS // 20)) * np.hanning(FS // 20)
            y[start:start+len(z)] += z * 0.6 / np.max(abs(z))
        yield name, y


def pulse(phase, oq):
    # Toy flow pulse. Hold the closing duration and shape fixed at 20% of a cycle.
    u = phase / (2*np.pi) % 1
    opening = oq - 0.2
    flow = np.where(u < opening, 0.5 - 0.5*np.cos(np.pi*u/opening),
                    np.where(u < oq, np.cos(np.pi*(u-opening)/0.4), 0))
    return np.diff(flow, prepend=0)


def samples():
    for path in sorted((OUT / "inputs").glob("*_usb.pcm")):
        x = np.fromfile(path, "<f8")
        i = np.argmax(abs(x) > 0.08 * max(abs(x)))
        yield path.stem, x[i:i+8*FS]
    for f0 in (100, 180, 240, 315):
        t = np.arange(2*FS) / FS
        phase = 2*np.pi*f0*t + 0.4*np.sin(2*np.pi*3*t)
        for vowel, formants in [("a", (750, 1200, 2700)), ("i", (350, 2200, 3100))]:
            x = sum(np.sin(k*phase)/k for k in range(2, 1+5000//f0))
            sources = {"clean": x + np.sin(phase), "h1": x + 2*np.sin(phase),
                       "oq45": pulse(phase, .45), "oq70": pulse(phase, .70)}
            for name, y in sources.items():
                for f, bw in zip((*formants, 4100, 4900), (70, 95, 140, 200, 250)):
                    r = np.exp(-np.pi*bw/FS)
                    y = signal.lfilter([1], [1, -2*r*np.cos(2*np.pi*f/FS), r*r], y)
                yield f"{vowel}{f0}.{name}", y * signal.windows.tukey(len(y), 0.1)


if __name__ == "__main__":
    inputs = OUT / "controls"
    inputs.mkdir(exist_ok=True)
    for key, x in samples():
        for suffix, y in (variants(x) if "." not in key else [("", x)]):
            name = key + ("." + suffix if suffix else "")
            (0.85*y/max(abs(y)) if suffix not in ("gain", "clean") else y).astype("<f8").tofile(inputs / (name + ".pcm"))
    for label in ENGINES:
        probe = OUT / label / "probe"

        subprocess.run(["dotnet", "run", "--no-build", "-c", "Release", "--",
                        inputs, OUT / label / "rows"], cwd=probe, check=True)
