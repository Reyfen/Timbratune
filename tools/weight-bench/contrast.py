"""Experimental fixed-grid mid-to-high energy contrast. No access to app estimates."""
import numpy as np


def contrast(x):
    # 40 ms windows every 20 ms at 44.1 kHz.
    frames = np.lib.stride_tricks.sliding_window_view(x, 1764)[::882]
    freq = np.fft.rfftfreq(1764, 1/44100)
    mid = (freq >= 500) & (freq < 1500)
    high = (freq >= 2000) & (freq < 3500)
    band = (freq >= 500) & (freq < 3500)
    energies = []
    for i in range(0, len(frames), 256):
        power = abs(np.fft.rfft(frames[i:i+256]*np.hanning(1764)))**2
        ac = np.fft.irfft(power*band)
        periodic = ac[:, 110:631].max(axis=1) > .5*ac[:, 0]
        energies.extend(zip(power[:, mid].sum(axis=1), power[:, high].sum(axis=1), periodic))
    m, h, periodic = np.array(energies).T
    good = (periodic > 0) & (m > np.percentile(m, 95)*.003) & (h > 0)
    if good.sum() < 10:
        return np.nan
    return np.median(10*np.log10(m[good]/h[good]))
