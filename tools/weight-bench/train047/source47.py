"""Additional per-cycle source probes, preserving the existing 0.4.6 waveforms and timing."""
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
import time
import numpy as np
import soundfile as sf
from grid import save,OUT,ROOT,population
from audio46 import db,center,harmonic,frames,interpolate,correction,track,tract,FS
from light_audio46 import read
from light_intervene46 import TRIALS,prepared,render
from acoustic import resample
from confidence_noise import degrade
from teachers import STEPS
from teachers_fetch import DIR as VVD

D = OUT/'weight047'
CACHE = D/'source2'
FIELDS = ['raw12','lp12','lp16','lp20','h1r','h1_4','h1_10','h2_4','h4_8','tilt','roll',
          'comb','comb_low','comb_high','crest','asym','dcrest','loud_tail','rough','balance',
          'consistency','slope12','h1raw','comb_tilt']


def source(v):
    f,t = track(v)
    p = frames(v,(f,t))
    a,hz = p['a'],p['hz']
    n = len(hz)
    level = p['level'][0]
    jump = db(np.linalg.norm(a[:,400:],axis=1))-db(np.linalg.norm(a[:,:400],axis=1))
    motion = abs(12*np.log2(np.maximum(1,np.interp(p['t']+.02,t,f))/
                            np.maximum(1,np.interp(p['t']-.02,t,f))))
    stable = (abs(jump)<7)&(p['periodicity']>.62)&(level>np.percentile(level,95)-22)&(motion<1.5)
    valid = stable.sum()>=2
    if not valid:
        stable = np.ones(n,bool)
    amp,noise = harmonic(v,p,6)
    H = db(amp)
    snr = H-db(noise)
    h = H+correction(p)
    def alt(order):
        poly = tract(a,hz,order)
        mat = db(abs(np.fft.rfft(poly,1024)))
        idx = np.rint(hz[:,None]*np.arange(1,13)*1024/FS).astype(int)
        value = H+center(np.take_along_axis(mat,idx,axis=1)).clip(-18,18)
        return value[:,0]-value[:,1]
    h12 = h[:,0]-h[:,1]
    # Normalize Fourier series peak amplitude by the corresponding frame RMS.
    rel = H[:,0]+db(4.)-level
    corrected = h-db(np.sqrt(np.sum((10**(h/20))**2,axis=1)))[:,None]
    x = center(np.log2(np.arange(1,13)))
    slope = center(h)@x/(x@x)
    residual = center(h)-slope[:,None]*x
    # Inverse filter the 50-ms frame, and compare the steepest cycle events to RMS.
    poly = tract(a,hz)
    z = np.fft.irfft(np.fft.rfft(a,1024)*np.fft.rfft(poly,1024))[:,128:672]
    z = center(z)/np.sqrt((center(z)**2).mean(1,keepdims=True)+1.e-12)
    deriv = np.diff(z,axis=1)
    # Orthogonal controls. Keep the samples per pitch cycle fixed across F0.
    block = interpolate(v,p['ix'],hz,6).reshape(n,6,-1)
    cycle = block.mean(1)
    period = db(np.linalg.norm(cycle,axis=1))-db(np.linalg.norm((block-cycle[:,None]).reshape(n,-1),axis=1)/np.sqrt(6))
    v4 = db(harmonic(v,p,4)[0])
    v8 = db(harmonic(v,p,8)[0])
    contrast = lambda u:u[:,0]-u[:,1]
    cols = np.c_[contrast(H),alt(12),h12,alt(20),rel,h[:,0]-h[:,2:4].mean(1),
        h[:,0]-h[:,7:10].mean(1),h[:,1]-h[:,3],h[:,3]-h[:,7],slope,residual[:,:3].mean(1),
        snr.mean(1),snr[:,:3].mean(1),snr[:,5:].mean(1),np.max(abs(z),1),abs((z**3).mean(1)),
        np.max(abs(deriv),1)/deriv.std(1).clip(1.e-9),np.quantile(abs(z),.95,axis=1),period,
        corrected[:,0],abs(contrast(v4)-contrast(v8)),contrast(v4)-contrast(v8),
        H[:,0]-db(np.linalg.norm(amp,axis=1)),snr[:,:3].mean(1)-snr[:,5:].mean(1)]
    assert cols.shape==(n,len(FIELDS)) and np.isfinite(cols).all()
    # Channels are independent at inference. No comparison to an original recording.
    u = cols[stable]
    lo,mid,hi = np.quantile(u,[.15,.5,.85],axis=0)
    split = level[stable]>=np.median(level[stable])
    change = np.median(u[split],0)-np.median(u[~split],0) if (~split).sum() else np.zeros_like(mid)
    features = np.r_[mid,lo,hi,change,mid-np.median(cols,0)]
    return dict(vals=features.astype('f'),stable=stable,extra=cols.astype('f'),
                valid=valid,seconds=len(v)/FS,frequency=np.median(hz[stable]))


def draw(job):
    from channels import paths
    from rooms import stimuli
    i,key,assigned,unseen = job
    dest = CACHE/f'{i}.npz'
    if dest.exists():
        return i
    sound,sr = sf.read(OUT/'libri'/(key+'.wav'))
    x = resample(sound,sr,44100)
    def series():
        yield from paths(x,key)
        yield from stimuli(x,assigned)
        yield from islice(stimuli(x,unseen),10)
        v = np.ascontiguousarray(resample(x,44100),dtype=float)
        analysis = prepared(v)
        for tag in TRIALS:
            yield resample(render(v,tag,analysis),FS,44100)
    rows,extras = [],{}
    for j,wave in enumerate(series()):
        v = np.ascontiguousarray(resample(wave,44100),dtype=float)
        row = source(v)
        kept,detail = row.pop('stable'),row.pop('extra')
        if j<2:
            prev = read(i,j)
            np.testing.assert_array_equal(kept,prev['support'])
            np.testing.assert_allclose(detail[:,2],prev['features'][:,9],atol=.00005)
            extras['frames'+str(j)] = detail
        rows.append(row)
    assert len(rows)==34
    save(dest,key=key,**extras,**{k:np.stack([r[k] for r in rows]) for k in rows[0]})
    return i


def examples():
    # Keep all independent examples out of every model fit.
    values = []
    for person in range(1,4):
        for phrase in ['hit','key']:
            for step in STEPS:
                key = f'{person:03d}/{step}/{phrase}.wav'
                u,sr = sf.read(VVD/key,always_2d=True)
                x = resample(u.mean(1),sr,44100)
                for w in [x,degrade(x,'medium',person-1,key,key)]:
                    values.append(source(resample(w,44100))['vals'])
    save(CACHE/'examples.npz',vals=np.stack(values))


def run():
    from rooms import assignment
    from unseen_rooms import reserved
    CACHE.mkdir(parents=True,exist_ok=True)
    t = time.monotonic()
    prior,new = assignment(),reserved()
    jobs = [(r.i,r.key,prior[r.i],new) for r in population('weight').itertuples()]
    with ProcessPoolExecutor(4) as pool:
        for i in pool.map(draw,jobs):
            if i%5==0 or i==129:
                print(i+1,round(time.monotonic()-t,1),flush=True)
    examples()


if __name__=='__main__':
    run()
