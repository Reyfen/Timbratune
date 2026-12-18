"""Independent time-domain pitch and direct Fourier measurements on a dense 10 ms grid.
No learning. Use each entire recording. Per-frame data never leave the ignored work folder.
"""
from concurrent.futures import ProcessPoolExecutor
import time
import numpy as np
from scipy import signal
from grid import save
from light_audio46 import waves,read,tract,resonance,FS
from audio46 import db,center
from source47 import D

S = D/'study'
DENSE = S/'dense'
FEATURES = ['time','f0','cmnd','level','jump','f1','f2','f3','h12','corrected','rel','tilt','high','comb',
            'separation','slope','periodic','standard','core','burst','bandwidth','high3','near2','motion']


def yin(block):
    # Fixed 40 ms summation per lag. Pick the first trough under 0.18 or the global minimum.
    x = block[:,:640]
    corr = np.fft.irfft(np.conj(np.fft.rfft(x,2048))*np.fft.rfft(block,2048))[:,:242]
    energy = np.c_[np.zeros(len(x)),np.cumsum(block**2,axis=1)]
    raw = np.maximum(0,(energy[:,640:882]-energy[:,:242])+energy[:,640:641]-2*corr)
    d = raw[:,1:]*np.arange(1,242)/np.cumsum(raw[:,1:],axis=1).clip(1.e-14)
    d = np.c_[np.ones(len(x)),d]
    lags = np.arange(27,230)
    ok = (d[:,lags]<d[:,lags-1])&(d[:,lags]<=d[:,lags+1])&(d[:,lags]<.18)
    k = lags[np.where(ok.any(1),ok.argmax(1),d[:,lags].argmin(1))]
    a,b,c = (d[np.arange(len(x)),k+j] for j in [-1,0,1])
    shift = (.5*(a-c)/(a+c-2*b).clip(1.e-9)).clip(-.5,.5)
    return FS/(k+shift),b


def log_at(values,hz,step):
    x = (hz/step).clip(0,values.shape[1]-1.001)
    i = x.astype(int)
    a = values[np.arange(len(values))[:,None],i]
    b = values[np.arange(len(values))[:,None],i+1]
    return a+(x-i)*(b-a)


def dense(x):
    # Independent pitch extraction. Time is aligned to the center of the analysis frame.
    ix = np.arange(480,len(x)-480,160)
    raw = x[ix[:,None]+np.arange(-400,481)]
    f,d = yin(raw)
    a = center(raw[:,:800])
    sig = np.hanning(800)
    level = db(np.sqrt((a*a).mean(1)))
    jump = db(np.linalg.norm(a[:,400:],axis=1))-db(np.linalg.norm(a[:,:400],axis=1))
    level -= np.percentile(level,95)
    motion = abs(12*np.log2(np.roll(f,2)/np.roll(f,-2)))
    motion[:2] = motion[-2:] = 99
    spec = np.abs(np.fft.rfft(a*sig,4096))*2/sig.sum()
    freq = np.fft.rfftfreq(4096,1/FS)
    harmonic = f[:,None]*np.arange(1,13)
    H = log_at(db(spec),harmonic,FS/4096)
    noise = log_at(db(spec),harmonic-f[:,None]*.5,FS/4096)
    poly = tract(a,f)
    pos = resonance(poly)
    inv = db(abs(np.fft.rfft(poly,1024)))
    corrected = H+center(log_at(inv,harmonic,FS/1024)).clip(-18,18)
    k = center(np.log2(np.arange(1,13)))
    slope = center(corrected)@k/(k@k)
    band = lambda low,high:db(np.linalg.norm(spec[:,(freq>=low)&(freq<high)],axis=1))
    ratio = band(2000,5000)-band(100,2000)
    separation = band(80,400)-band(400,1350)
    # Flag abrupt low-frequency events. These can be voiced transients or air bursts.
    bass = band(20,155)-band(155,3500)
    periodic = (d<.23)&(level>-26)
    standard = periodic&(abs(jump)<7)&(level>-22)&(motion<1.5)
    # Further remove frames close to a detected periodicity boundary, even if periodic themselves.
    core = (standard & (d<.12)&(abs(jump)<4)&(motion<.80)&
            (np.convolve(periodic.astype(int),np.ones(7),mode='same')==7))
    burst = (bass>0)&(abs(jump)>7)&(level>-26)&(d>.23)
    rel = H[:,0]-db(np.sqrt((a*a).mean(1)))
    matrix = np.c_[ix/FS,f,d,level,jump,pos,H[:,0]-H[:,1],corrected[:,0]-corrected[:,1],rel,
                slope,ratio,(H[:,:6]-noise[:,:6]).mean(1),separation,center(H)@k/(k@k),
                periodic,standard,core,burst,bass,band(3000,5000)-band(300,1200),abs(pos[:,0]-2*f),motion]
    assert matrix.shape[1]==len(FEATURES)
    return dict(data=matrix.astype('f'),h=center(H).astype('f'),adj=center(corrected).astype('f'))


def worker(i):
    path = DENSE/f'{i}.npz'
    if path.exists():
        return i
    bundle = {}
    for j,u in enumerate(waves(i)):
        data = dense(u)
        assert np.isfinite(data['adj']).all()
        bundle.update({k+str(j):v for k,v in data.items()})
    save(path,**bundle)
    return i


def run():
    DENSE.mkdir(exist_ok=True,parents=True)
    t = time.monotonic()
    with ProcessPoolExecutor(3) as pool:
        for i in pool.map(worker,range(130)):
            if (i+1)%10==0:
                print(i+1,round(time.monotonic()-t,1),flush=True)


if __name__=='__main__':
    run()
