"""Independent phase relationships and inverse-filtered pulse morphology from waveform audio."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from time import monotonic
import numpy as np
from scipy import signal
from audio46 import FS,track,frames,interpolate
from frames49 import DIR,OLD,KEEP,libri,tt,OUT,save,resample,population,ears
from source47 import STEPS,VVD,degrade
import soundfile as sf

PULSE = ['naq_proxy','half_height','rise_fall_ratio','skew','kurtosis','crest',
         'closing_width','derivative_kurtosis','flow_h12','flow_h14']
PHASE = [f'{part}_{i}' for part in ('cos','sin','concentration') for i in range(2,8)]


def lpc(x,degree):
    a = (x-x.mean(1,keepdims=True))*np.hanning(x.shape[1])
    corr = np.fft.irfft(abs(np.fft.rfft(a,2048))**2,2048)[:,:degree+1]
    corr /= corr[:,:1].clip(1.e-16)
    coeff = np.ones((len(a),1))
    error = np.full(len(a),1.0001)
    for k in range(1,degree+1):
        gain = (-(coeff*corr[:,k:0:-1]).sum(1)/error.clip(1.e-8)).clip(-.999,.999)
        coeff = np.pad(coeff,((0,0),(0,1)))
        coeff += gain[:,None]*coeff[:,::-1]
        error *= 1-gain*gain
    return coeff


def inv(x,a):
    return np.fft.irfft(np.fft.rfft(x,1024)*np.fft.rfft(a,1024),1024)[:,:x.shape[1]]


def tract(x,degree):
    """Two estimates of the tract interleaved with low-order source estimation."""
    den = [1.,-.99]
    first = lpc(inv(x,lpc(x,1)),degree)
    flow = signal.lfilter([1.],den,inv(x,first),axis=1)
    filtered = signal.lfilter([1.],den,inv(x,lpc(flow,3)),axis=1)
    return lpc(filtered,degree)


def phasors(h):
    # Second phase differences cancel a common time shift and recording polarity.
    q = h/abs(h).clip(1.e-14)
    return q[:,:6]*q[:,2:8]*np.conj(q[:,1:7])**2


def pulse(h):
    # Reconstruct a smooth periodic pulse at fixed samples per period.
    v = np.fft.irfft(np.pad(h,((0,0),(1,0))),n=128)
    deriv = .5*(np.roll(v,-1,1)-np.roll(v,1,1))
    sign = np.where(deriv.max(1)>-deriv.min(1),-1.,1.)[:,None]
    v *= sign
    deriv *= sign
    peak = (-deriv.min(1)).clip(1.e-14)
    positive = deriv.max(1).clip(1.e-14)
    span = np.ptp(v,axis=1).clip(1.e-14)
    z = v/v.std(1,keepdims=True).clip(1.e-14)
    d = deriv/deriv.std(1,keepdims=True).clip(1.e-14)
    amp = 20*np.log10(abs(h).clip(1.e-14))
    return np.c_[span/(128*peak),((v-v.min(1)[:,None])>.5*span[:,None]).mean(1),
        np.log(positive/peak),(z**3).mean(1),(z**4).mean(1),abs(d).max(1),
        (-deriv>.5*peak[:,None]).mean(1),(d**4).mean(1),amp[:,0]-amp[:,1],amp[:,0]-amp[:,3]]


def summary(x):
    q = np.quantile(x,[.15,.5,.85],axis=0)
    return np.r_[q[1],q[2]-q[0]]


def features(v):
    x = np.ascontiguousarray(v,float)
    p = frames(x,track(x))
    good = p['w'][1]>0
    assert good.any()
    idx,hz,a = (p[k][good] for k in ['ix','hz','a'])
    part = interpolate(x,idx,hz,6)
    h = np.fft.rfft(part*np.hanning(part.shape[1]))[:,6:61:6]
    omega = 2*np.pi*hz[:,None]*np.arange(1,11)/FS
    z = np.exp(-1j*omega)
    filtered = []
    for order in [12,16,20]:
        coeff = tract(a,order)
        response = np.polynomial.polynomial.polyval(z,coeff.T[:,:,None],tensor=False)
        filtered.append(h*response/(1-.99*z))
    shapes = np.stack([pulse(q) for q in filtered])
    robust = np.median(shapes,axis=0)
    phase = []
    for series in (h,filtered[1]):
        rho = phasors(series).mean(0)
        phase.extend([rho.real,rho.imag,abs(rho)])
    phase = np.concatenate(phase)
    # Contrasts among frames within one recording. Neither level nor pitch is a target.
    def contrast(x):
        hi = x>=np.median(x)
        if hi.all():
            return np.zeros(robust.shape[1])
        return np.median(robust[hi],0)-np.median(robust[~hi],0)
    motion = np.r_[contrast(p['level'][0,good]),contrast(hz)]
    vals = np.r_[summary(robust),np.median(np.ptp(shapes,axis=0),axis=0),phase,motion]
    assert vals.shape==(86,) and np.isfinite(vals).all()
    return vals


def samples(corpus,i,info):
    if corpus=='rated':
        for x in libri(info):
            yield resample(x,44100)
    elif corpus=='tt':
        for x in tt(i):
            yield resample(x,44100)
    elif corpus=='ears':
        for x in ears.controls(*info):
            yield resample(x[1],44100)
    elif corpus=='teacher':
        person,phrase = i//2+1,['hit','key'][i%2]
        for step in STEPS:
            key = f'{person:03d}/{step}/{phrase}.wav'
            u,sr = sf.read(VVD/key,always_2d=True)
            x = resample(u.mean(1),sr,44100)
            for w in [x,degrade(x,'medium',person-1,key,key)]:
                yield resample(w,44100)


def task(job):
    name,i,info = job
    dest = DIR/f'pulse/{name}-{i}.npz'
    if not dest.exists():
        save(dest,x=np.stack([features(u) for u in samples(*job)]),index=i)
    return i


def run(names,workers):
    keys = population('weight').key
    specs = {'rated':[(int(i),keys[i]) for i in KEEP],'tt':[(i,None) for i in range(8)],
             'ears':list(enumerate(ears.jobs())),'teacher':[(i,None) for i in range(6)]}
    start = monotonic()
    with ProcessPoolExecutor(workers) as pool:
        for name in names:
            work = [(name,i,info) for i,info in specs[name]]
            data = []
            for n,i in enumerate(pool.map(task,work),1):
                with np.load(DIR/f'pulse/{name}-{i}.npz') as f:
                    data.append(f['x'])
                if n%10==0 or n==len(work):
                    print(name,n,len(work),round(monotonic()-start,1),flush=True)
            save(DIR/f'pulse/{name}.npz',x=np.stack(data),ids=[job[1] for job in work])


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('corpora',nargs='+',choices=['rated','tt','ears','teacher'])
    parser.add_argument('--workers',type=int,default=2)
    args = parser.parse_args()
    run(args.corpora,args.workers)
