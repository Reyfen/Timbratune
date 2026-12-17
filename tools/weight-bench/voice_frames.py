"""Audio-only features. The pitch tracker never receives reference pitch or contact data."""
import numpy as np
from scipy import signal
import pyworld
from acoustic import FS, BANDS, CUTS, resample

HARM = ["h12","h24","h14","h35","h26","periodic","log_pitch"]
COLUMNS = BANDS + HARM


def analyze(x, fs):
    x = np.ascontiguousarray(resample(x, fs), dtype=float)
    if len(x)<800:
        return np.empty(0),np.empty((0,len(COLUMNS)))
    f,t = pyworld.dio(x, FS, f0_floor=70, f0_ceil=600, frame_period=10.)
    f = pyworld.stonemask(x,f,t,FS)
    indices = np.flatnonzero((f>=70)&(f<=600)&(t>=.025)&(t<len(x)/FS-.025))[::2]
    # Avoid allocating FFT matrices for a full song.
    if len(indices)>1200:
        indices=indices[np.linspace(0,len(indices)-1,1200).astype(int)]
    if not len(indices):
        return np.empty(0),np.empty((0,len(COLUMNS)))
    pitch=f[indices]
    times=t[indices]
    frame=x[np.rint(times[:,None]*FS).astype(int)+np.arange(-400,400)]
    frame=frame-frame.mean(axis=1,keepdims=True)
    win=frame*np.hanning(800)
    n=1024
    freq=np.fft.rfftfreq(n,1/FS)
    p=abs(np.fft.rfft(win,n=n))**2
    energy=np.stack([p[:,(freq>=l)&(freq<h)].sum(axis=1) for l,h in zip(CUTS,CUTS[1:])],axis=1)
    loud=energy[:,2:-1].sum(axis=1)
    keep=(loud>max(1e-12,np.percentile(loud,95)*.003))
    def db(e):
        return 10*np.log10(e+1e-18)
    bands=db(energy)-db(loud)[:,None]
    # Sample the peaks locally, at each of the first six harmonics.
    k=np.rint(pitch[:,None]*np.arange(1,7)*n/FS).astype(int)
    peaks=db(p[np.arange(len(k))[:,None,None],k[:,:,None]+np.arange(-1,2)].max(axis=2))
    h1,h2,h3,h4,h5,h6=peaks.T
    lag=np.rint(FS/pitch).astype(int)
    late=frame[:,240:560]
    early=frame[np.arange(len(lag))[:,None],np.arange(240,560)-lag[:,None]]
    corr=(late*early).sum(axis=1)/np.sqrt((late**2).sum(axis=1)*(early**2).sum(axis=1)+1e-18)
    keep&=corr>.45
    return times[keep], np.column_stack([bands,h1-h2,h2-h4,h1-h4,h3-h5,h2-h6,
                                        corr,np.log2(pitch/200)])[keep]


def contact(x, fs, times, f0):
    """Threshold-occupancy proxy from three synchronized EGG cycles, higher = more contact.
    Not a glottal-area open quotient. Drop weak or inconsistent cycles."""
    y = signal.sosfiltfilt(signal.butter(4,[35,1800],fs=fs,btype="bandpass",output="sos"),x)
    center=np.rint(times*fs).astype(int)
    cycle=fs/np.maximum(f0,65)
    phases=np.arange(3*96)/96-1.5
    i=center[:,None]+np.rint(cycle[:,None]*phases).astype(int)
    a=y[i.clip(0,len(y)-1)].reshape(len(center),3,96)
    a-=a.mean(axis=2,keepdims=True)
    span=np.ptp(a,axis=2)
    a=(a-a.min(axis=2,keepdims=True))/(span[:,:,None]+1e-15)
    consistent=(np.max(np.sqrt(np.mean(np.diff(a,axis=1)**2,axis=2)),axis=1)<.18)
    valid=consistent&(span.min(axis=1)>.006)&(f0>65)
    def fraction(q):
        return (a>q).mean(axis=2).mean(axis=1)
    return valid,fraction(.35),fraction(.5),span.min(axis=1),np.max(np.sqrt(np.mean(np.diff(a,axis=1)**2,axis=2)),axis=1)
