"""Audio and feature interventions. Reuse analyses, never labels, across cells."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import time
import numpy as np
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.signal import lfilter
import pyworld
import soundfile as sf
from source_features import track,tract,FS
from grid import ROOT,PRIOR,CORPUS,GRID,FACTORS,save,definition
from acoustic import resample
from confidence_noise import degrade,seed
from prepare45 import manifest


def db(x):
    return 20*np.log10(np.maximum(x,1.e-10))


def center(x):
    return x-x.mean(-1,keepdims=True)


def pitch_versions(v,allow=True):
    f,t = track(v)
    yield v,(f,t)
    if allow:
        median = np.median(f[f>0]) if np.any(f>0) else 160.
        sp = pyworld.cheaptrick(v,f,t,FS,f0_floor=70)
        ap = pyworld.d4c(v,f,t,FS,fft_size=2*(sp.shape[1]-1))
        for p in (np.where(f>0,median,0.),np.where(f>0,(f*160/median).clip(65,590),0.),
                  np.where(f>0,160.,0.)):
            u = pyworld.synthesize(p,sp,ap,FS)
            yield u,track(u)


def frames(v,ft):
    f,t = ft
    ok = (t>.08)&(t<len(v)/FS-.08)
    ids = np.flatnonzero(ok&(f>=70)&(f<=600))[::3]
    fallback = len(ids)<5
    if fallback:
        ids = np.flatnonzero(ok)[::3]
    if len(ids)>240:
        ids = ids[np.linspace(0,len(ids)-1,240).astype(int)]
    hz = np.where(f[ids]>=70,f[ids],160.).clip(70,600)
    ix = np.rint(t[ids]*FS).astype(int)
    a = center(v[ix[:,None]+np.arange(-400,400)])
    level = db(np.sqrt((a*a).mean(1)))
    keep = level>np.percentile(level,95)-28
    a,ix,hz,level = (u[keep] for u in (a,ix,hz,level))
    n = np.arange(-160,160)
    lag = np.rint(FS/hz).astype(int)
    z = center(v[ix[:,None]+n])
    zz = center(v[(ix-lag)[:,None]+n])
    periodicity = (z*zz).sum(1)/np.sqrt((z*z).sum(1)*(zz*zz).sum(1)+1.e-20)
    # Reject large level onsets and low periodicity. Never discard an utterance.
    jump = db(np.linalg.norm(a[:,400:],axis=1))-db(np.linalg.norm(a[:,:400],axis=1))
    stable = (abs(jump)<7)&(periodicity>.62)
    if stable.sum()<min(5,len(ix)):
        stable = periodicity>=np.median(periodicity)
    clip = db(np.sqrt((v*v).mean()))
    levels = np.stack([level,level-clip-25,level-gaussian_filter1d(level,4)-25])
    # Normalize power over retained frames. Cap absolute-level effects.
    weights = 10**(np.clip(levels+25,-30,20)/20.)
    weight = np.stack([weights,weights*stable],axis=1).reshape(6,-1)
    weight /= weight.sum(-1,keepdims=True)
    levels = np.repeat(levels,2,axis=0)
    return dict(a=a,ix=ix,hz=hz,level=levels,w=weight,periodicity=periodicity,
                fallback=fallback,clip=clip,t=ix/FS)


def pool(frame,feat,rule):
    # Explicitly retain frame gain statistics even when spectral shapes are relative.
    x = np.column_stack([rule,feat])
    w,l = frame['w'],frame['level']
    m = w@x
    sd = np.sqrt(np.maximum(0,w@(x*x)-m*m))
    gain = (w*l).sum(1)
    return np.column_stack([m,sd,gain,np.sqrt((w*(l-gain[:,None])**2).sum(1)),
                            (w*(l-gain[:,None]))@x,np.full(6,float(frame['fallback']))])


def sequence(frame,feat):
    # 100 ms bins retain elapsed time, including gaps. Last column is presence.
    ids = (frame['t']*10).astype(int)
    x = np.column_stack([feat,frame['level'][1],frame['periodicity'],np.ones(len(ids))])
    total = np.zeros((max(ids)+1,x.shape[1]))
    np.add.at(total,ids,x)
    total /= total[:, -1:].clip(1)
    return total.astype('f')


def interpolate(v,ix,hz,cycles):
    u = ix[:,None]+np.arange(-32*cycles,32*cycles)*FS/(64*hz[:,None])
    k = np.floor(u).astype(int).clip(0,len(v)-2)
    return center(v[k]+(v[k+1]-v[k])*(u-k).clip(0,1))


def harmonic(v,p,cycles):
    u = interpolate(v,p['ix'],p['hz'],cycles)
    amp = abs(np.fft.rfft(u*np.hanning(u.shape[1])))/u.shape[1]
    h = np.arange(1,13)*cycles
    return amp[:,h],amp[:,h-cycles//2]


def correction(p):
    coeff = tract(p['a'],p['hz'])
    inv = db(abs(np.fft.rfft(coeff,1024)))
    pos = np.rint(p['hz'][:,None]*np.arange(1,13)*1024/FS).astype(int)
    return center(np.take_along_axis(inv,pos,axis=1)).clip(-18,18)


def smooth(x,width):
    return gaussian_filter1d(x,width,axis=1,mode='nearest') if width else x


def weight(v,p):
    peak,noise = harmonic(v,p,6)
    h = center(db(peak))
    inv = correction(p)
    result = []
    for amount in FACTORS['weight']['tract']:
        for width in FACTORS['weight']['smoothing']:
            a = smooth(h+amount*inv,width)
            z = np.column_stack([a,p['periodicity'],(db(peak)-db(noise)).reshape(-1,4,3).mean(2)])
            result.append(pool(p,z,a[:,1]-a[:,0]))
    return np.vstack(result),sequence(p,np.c_[h,h+inv,db(peak)-db(noise)])


def spectrum(p):
    return abs(np.fft.rfft(p['a']*np.hanning(800),n=1024))[:,:385]/800


def size(v,p):
    spec = db(spectrum(p))
    freq = np.arange(spec.shape[1])*FS/1024
    logf = center(np.log2(np.maximum(freq,150)))
    slope = (spec@logf/(logf@logf)).clip(-12,0)
    bands = [(800,2400),(2000,3450),(3100,4600)]
    result = []
    for tilt in FACTORS['size']['tilt']:
        for blur in FACTORS['size']['blur_hz']:
            a = smooth(spec-tilt*slope[:,None]*logf,blur*1024/FS)
            peaks = a==maximum_filter1d(a,11,axis=1)
            us = []
            for lo,hi in bands:
                mask = (freq>=lo)&(freq<hi)
                us.append(freq[mask][np.argmax((a+25*peaks)[:,mask],axis=1)])
            ratios = np.log(np.array([1500,2500,3500])/np.stack(us,axis=1))
            shape = center(a[:,8:368].reshape(-1,36,10).mean(2))
            result.append(pool(p,np.c_[shape,ratios],ratios.mean(1)))
    return np.vstack(result),sequence(p,shape)


def breath(v,p):
    inv = correction(p)
    windows = {c:harmonic(v,p,c) for c in FACTORS['breath']['cycles']}
    result = []
    for amount in FACTORS['breath']['tract']:
        for sub in FACTORS['breath']['subtract']:
            for cycles,(peak,noise) in windows.items():
                floor = np.quantile(noise,.1,axis=0)
                def cleaned(a):
                    return db(np.maximum(a-sub*floor,a*.1))+amount*inv
                h,n = cleaned(peak),cleaned(noise)
                d = (n-h).clip(-60,30)
                z = np.c_[center(h),n-h.mean(1,keepdims=True),d,p['periodicity']]
                result.append(pool(p,z,d.mean(1)))
                if cycles==6 and sub==0 and amount==0:
                    seq = sequence(p,z)
    return np.vstack(result),seq


def impression(v,p):
    mag = spectrum(p)[:,1:385]
    floor = np.quantile(mag,.1,axis=0)
    pitch = np.log2(p['hz']/160.)
    result = []
    for sub in FACTORS['impression']['subtract']:
        b = np.maximum(mag-sub*floor,.1*mag)
        curve = center(smooth(db(b).mean(0,keepdims=True),20)).clip(-16,16)
        for eq in FACTORS['impression']['equalize']:
            for derev in FACTORS['impression']['dereverb']:
                # Approximate delayed energy from earlier voiced frames only.
                prev = np.vstack([np.zeros_like(b[:1]),b[:-1]])
                prev[np.r_[False,np.diff(p['t'])>.06]] = 0.
                a = db(np.maximum(b-derev*prev,.1*b))-eq*curve
                bands = center(a.reshape(-1,32,12).mean(2))
                z = np.c_[bands,pitch,p['periodicity']]
                result.append(pool(p,z,-pitch+.025*(bands[:,4:8].mean(1)-bands[:,11:16].mean(1))))
    return np.vstack(result),sequence(p,z)


def contact(v,p):
    # Three cycle alignments, inverse filter emphasis and multi-cycle averaging.
    hz,ix = p['hz'],p['ix']
    a = tract(p['a'],hz)
    sample = ix[:,None]+np.arange(-120,120)
    phase = abs(sample-ix[:,None])<FS/hz[:,None]*.5
    local = v[sample]
    peak = np.where(phase,local,-np.inf).argmax(1)
    fall = np.where(phase,local-v[sample+1],-np.inf).argmax(1)
    centers = [ix,ix+peak-120,ix+fall-120]
    result = []
    # Apply each frame's inverse filter to the original time-domain sound.
    win = v[ix[:,None]+np.arange(-1080,1081)]
    history = np.lib.stride_tricks.sliding_window_view(win,a.shape[1],axis=1)
    filtered = np.einsum('ijk,ik->ij',history,a[:,::-1])
    raw = win[:,a.shape[1]-1:]
    def normalize(x):
        return center(x)/(x.std(1,keepdims=True)+1.e-9)
    raw,filtered = normalize(raw),normalize(filtered)
    for alignment,c in enumerate(centers):
        u = (c-ix)[:,None]+1080-(a.shape[1]-1)+np.arange(-256,256)*FS/(64*hz[:,None])
        j = np.floor(u).astype(int).clip(0,raw.shape[1]-2)
        def interp(x):
            b = np.take_along_axis(x,j,1)
            return b+(np.take_along_axis(x,j+1,1)-b)*(u-j).clip(0,1)
        orig,res = interp(raw),interp(filtered)
        for strength in FACTORS['contact']['tract']:
            wave = orig*(1-strength)+res*strength
            for cycles in FACTORS['contact']['cycles']:
                left = 256-32*cycles
                parts = wave[:,left:left+64*cycles].reshape(-1,cycles,64)
                avg = normalize(parts.mean(1))
                occ = (avg>avg.min(1,keepdims=True)+.35*np.ptp(avg,axis=1,keepdims=True)).mean(1)
                # The polarity and duty cycle of a microphone waveform are proxies.
                h = center(db(abs(np.fft.rfft(avg))[:,1:13]))
                z = np.c_[avg.reshape(-1,16,4).mean(2),h,occ,np.mean(avg**3,1),
                          np.mean(avg**4,1),parts.std(1).mean(1),p['periodicity']]
                result.append(pool(p,z,h[:,1]-h[:,0]))
                if alignment==2 and strength==1 and cycles==4:
                    seq = sequence(p,z)
    return np.vstack(result),seq


METHODS = dict(weight=weight,size=size,impression=impression,contact=contact,breath=breath)


def analyze(v,targets):
    out = {}
    for i,(signal,ft) in enumerate(pitch_versions(np.ascontiguousarray(v,float),
                                                bool(set(targets)&{'weight','size'}))):
        p = frames(signal,ft)
        for name in targets:
            if i and name not in {'weight','size'}:
                continue
            block,seq = METHODS[name](signal,p)
            out.setdefault(name,[]).append(block)
            if not i:
                out[name+'_sequence'] = seq
    for name in targets:
        out[name] = np.vstack(out[name]).astype('f')
        assert len(out[name])==len(GRID[name])
    assert all(np.isfinite(v).all() for v in out.values())
    return out


def worker(job):
    name,index,key,path = job
    dest = ROOT/'inputs'/name/f'{index}.npz'
    if dest.exists():
        with np.load(dest) as f:
            assert f['key'].item()==key
        return name
    x,sr = sf.read(path)
    x = resample(x,sr,44100)
    chosen = [k for k,c in CORPUS.items() if c==name]
    out = [analyze(resample(u,44100),chosen) for u in (x,degrade(x,'medium',seed(key)%4,key,key))]
    result = {}
    for k in out[0]:
        rows = [z[k] for z in out]
        if k.endswith('_sequence'):
            length = min(300,max(map(len,rows)))
            rows = [np.pad(r[:length],((0,length-min(length,len(r))),(0,0))) for r in rows]
            rows = [np.pad(r,((0,300-length),(0,0))) for r in rows]
        result[k] = np.stack(rows)
    save(dest,key=key,**result)
    return name


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,default=5)
    parser.add_argument('--limit',type=int)
    args = parser.parse_args()
    start = time.monotonic()
    listing = manifest()
    for k in GRID:
        ROOT.mkdir(exist_ok=True,parents=True)
        definition(k).to_csv(ROOT/(k+'-grid.csv'))
    frozen = __import__('pandas').read_csv(PRIOR/'manifest.csv')
    assert list(listing.key)==list(frozen.key)
    jobs = [(r.name,r.i,r.key,r.path) for r in listing.itertuples()]
    if args.limit:
        jobs = [v for v in jobs if v[1]<args.limit]
    with ProcessPoolExecutor(args.workers) as pool:
        for i,k in enumerate(pool.map(worker,jobs,chunksize=2),1):
            if i%50==0 or args.limit or i==len(jobs):
                print(k,i,len(jobs),round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    main()
