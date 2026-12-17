"""Separate periodic shape and tract envelope before fitting any listener ratings."""
import numpy as np
from scipy.ndimage import gaussian_filter1d
import pyworld

FS = 16000
H = 12


def track(x):
    x = np.ascontiguousarray(x, dtype=float)
    f, t = pyworld.dio(x, FS, f0_floor=70, f0_ceil=600, frame_period=5.)
    return pyworld.stonemask(x, f, t, FS), t


def tract(frame, pitch, order=16):
    # Regularized LP on pre-emphasized frames. Taper the autocorrelation at
    # long lags to discourage fitting the individual harmonics as formants.
    z = (frame[:, 1:] - .97*frame[:, :-1]) * np.hanning(frame.shape[1]-1)
    r = np.fft.irfft(abs(np.fft.rfft(z, n=2048))**2)[:, :order+1]
    r = r / np.maximum(r[:, :1], 1.e-20)
    width = np.maximum(90., .55*pitch)
    r *= np.exp(-.5*(np.pi * width[:, None]*np.arange(order+1)/FS)**2)
    r[:, 0] += .003
    j = np.arange(order)
    mat = r[:, abs(j[:, None]-j)]
    a = np.linalg.solve(mat, -r[:, 1:, None])[:, :, 0]
    # The LPC polynomial approximates the *inverse* tract filter.
    poly = np.column_stack([np.ones(len(r)), a])
    return poly


def relative(level):
    return level - level.mean(axis=1, keepdims=True)


def summarize(x):
    p = np.quantile(x, [.15, .5, .85], axis=0)
    return np.r_[p[1], p[2]-p[0], x.mean(0)]


def simplify(x, ft=None):
    """Match harmonic number across pitch. No F0 or formant values in the source vector."""
    x = np.asarray(x, dtype=float)
    f, t = track(x) if ft is None else ft
    ids = np.flatnonzero((f>=70) & (f<=600) & (t>.046) & (t<len(x)/FS-.046))[::4]
    if len(ids)>600:
        ids = ids[np.linspace(0,len(ids)-1,600).astype(int)]
    if not len(ids):
        raise ValueError('No periodic frames')
    pitch = f[ids]
    center = np.rint(t[ids]*FS).astype(int)
    frame = x[center[:, None]+np.arange(-400,400)]
    frame -= frame.mean(1,keepdims=True)
    # Six periods sampled at a common phase spacing. Use the same window and
    # harmonic count for comparisons, including the uncorrected baseline.
    sample = center[:,None] + np.arange(-192,192)*FS/(64*pitch[:,None])
    k = sample.astype(int)
    u = x[k] + (sample-k)*(x[k+1]-x[k])
    u -= u.mean(1,keepdims=True)
    left,right = u[:,:-64], u[:,64:]
    corr = (left*right).sum(1)/np.sqrt((left**2).sum(1)*(right**2).sum(1)+1.e-20)
    power = (u**2).mean(1)
    keep = (corr>.50) & (power > np.quantile(power,.95)*.005)
    if not keep.any():
        raise ValueError('Insufficient periodic energy')
    pitch,frame,u,corr = pitch[keep],frame[keep],u[keep],corr[keep]
    harmonics = np.arange(1,H+1)
    spectrum = 20*np.log10(abs(np.fft.rfft(u*np.hanning(u.shape[1])))+1.e-10)
    peaks = spectrum[:, 6*harmonics]
    noise = spectrum[:, 6*harmonics-3]
    peaks = np.maximum(peaks, peaks.max(1,keepdims=True)-55)
    a = tract(frame,pitch)
    inv = 20*np.log10(abs(np.fft.rfft(a,n=1024))+1.e-7)
    freq = pitch[:,None]*harmonics
    j = np.rint(freq*1024/FS).astype(int)
    correction = relative(inv[np.arange(len(j))[:,None], j]).clip(-18,18)
    raw = relative(peaks)
    smooth = lambda v: gaussian_filter1d(v,.85,axis=1,mode='nearest')
    partial = smooth(relative(raw+.5*correction))
    reduced = smooth(relative(raw+correction))
    blur = smooth(raw)
    # Include the unsmoothed low-harmonic contrast, periodicity and broad
    # harmonic/noise differences in a separate branch, never label these OQ.
    local = relative(raw+correction)
    shape = np.column_stack([corr, local[:,0]-local[:,1], local[:,0]-local[:,3],
                             local[:,:2].mean(1)-local[:,4:8].mean(1),
                             local[:,:4].mean(1)-local[:,8:].mean(1),
                             (peaks-noise).reshape(-1,4,3).mean(2)])
    result = {key:summarize(z) for key,z in dict(raw=raw, smooth=blur, partial=partial,
               reduced=reduced, detail=shape, envelope=correction).items()}
    result['frames'] = np.array([len(pitch),np.median(pitch), np.std(12*np.log2(pitch))])
    assert all(np.isfinite(v).all() for v in result.values())
    return result


def normalized(x, ft):
    # Resynthesis control, flattened within-clip pitch, then one common F0.
    f,t = ft
    sp = pyworld.cheaptrick(x, f, t, FS, f0_floor=70)
    ap = pyworld.d4c(x, f, t, FS, fft_size=2*(sp.shape[1]-1))
    for label, rate in [('vocoder',None), ('flat',np.median(f[f>0])), ('fixed',160.)]:
        freq = f if rate is None else np.where(f>0, rate, 0.)
        yield label, pyworld.synthesize(freq,sp,ap,FS)
