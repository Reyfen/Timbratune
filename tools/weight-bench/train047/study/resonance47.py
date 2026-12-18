"""Fixed-source controls with explicit known harmonics. No speech labels or models are generated."""
import time
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from source_features import tract,FS
from audio46 import db,center
from grid import PRIOR
from acoustic import DATA
from cohorts47 import read,S,group,previous,GROUPS


def check_size():
    d = pd.read_csv(PRIOR/'manifest.csv').query("name=='vtr'").reset_index(drop=True)
    truth = d['size'].values
    vals = []
    for r in d.itertuples():
        with np.load(PRIOR/f'vtr/{r.i}.npz') as raw:
            vals.append(raw['dsp'][:,1])
    values = np.stack(vals)
    pairs = np.array([p for _,g in d.groupby('speaker') for p in combinations(g.index,2)])
    a,b = pairs.T
    results = []
    for path in range(2):
        est = values[:,path]
        error = est-truth
        within = abs(error[a]-error[b])
        use = abs(truth[a]-truth[b])>=.04
        med = d.assign(guess=est).groupby('speaker')[['size','guess']].median()
        results.append(dict(path=path,n=len(est),people=len(med),rho=spearmanr(truth,est).statistic,
          reader_rho=spearmanr(med['size'],med.guess).statistic,median_bias=np.median(error),
          med_abs=np.median(abs(error)),p90=np.quantile(abs(error),.9),same_speaker_gap=np.median(within),
          pairs=use.sum(),right=(((est[a]-est[b])*(truth[a]-truth[b])>0)&use).sum()))
    pd.DataFrame(results).to_csv(S/'vtr-size.csv',index=False)
    print(pd.DataFrame(results).round(3).to_string(index=False),flush=True)


def synthetic(hz,peaks,gap=7.,bandwidth=1.):
    # Synthetic steady harmonic complexes, with the same H1-H2 for every input frame.
    # Cascade of four all-pole resonators. Deliberately different from the LPC analysis.
    k = np.arange(1,33)
    freq = hz[:,None]*k
    z = np.exp(-2j*np.pi*freq/FS)
    A = np.broadcast_to(k[None,:]**(-gap/(20*np.log10(2))),freq.shape).copy()
    A[freq>7400] = 0
    for j,bw in enumerate([80,110,160,240]):
        r = np.exp(-np.pi*bw*bandwidth/FS)
        omega = 2*np.pi*peaks[:,j:j+1]/FS
        A /= abs(1-2*r*np.cos(omega)*z+r*r*z*z)
    A /= np.linalg.norm(A,axis=1,keepdims=True)
    # Synthesize the exact harmonic line amplitudes at arbitrary F0. All cases share phase law.
    coeff = A*np.exp(1j*.11*k*k)
    phase = np.exp(2j*np.pi*hz[:,None]*np.arange(-400,400)/FS)
    osc = phase.copy()
    samples = np.zeros_like(phase.real)
    for j in range(len(k)):
        samples += (osc*coeff[:,j:j+1]).real
        osc *= phase
    y = center(samples)
    raw = db(A[:,0])-db(A[:,1])
    results = dict(raw=raw,rel=db(A[:,0])+10*np.log10(2))
    for order in [12,16,20]:
        lp = tract(y,hz,order)
        spectrum = db(abs(np.fft.rfft(lp,1024)))
        idx = np.rint(hz[:,None]*np.arange(1,13)*1024/FS).astype(int)
        adj = center(np.take_along_axis(spectrum,idx,axis=1)).clip(-18,18)
        results['lp'+str(order)] = raw+adj[:,0]-adj[:,1]
    return pd.DataFrame(results)


def series(hz,peaks,gap=7.,bandwidth=1.):
    return pd.concat([synthetic(hz[i:i+200],peaks[i:i+200],gap,bandwidth)
                      for i in range(0,len(hz),200)],ignore_index=True)


def controls():
    ft = pd.read_csv(DATA/'labels/formants_tracks.csv')
    valid = ft.query('200<F1<1000 and 750<F2<2950 and 1600<F3<4000 and 2850<F4<5000 and F2-F1>180 and F3-F2>180 and F4-F3>180')
    # One tract per annotated record. Same tract evaluated at every prescribed pitch and contrast.
    sel = valid.groupby('rec_id').sample(n=1,random_state=4731)
    peaks = sel[['F1','F2','F3','F4']].values
    effects,shifts = [],[]
    for gap in [3.,7.,11.]:
        tests = {}
        for pitch in [110,140,170,200,230,260]:
            x = series(np.full(len(peaks),pitch),peaks,gap)
            tests[pitch] = x
            for key in x.columns:
                metric = x[key].values
                effects.append(dict(gap=gap,pitch=pitch,n=len(x),method=key,median=np.median(metric),
                        q10=np.quantile(metric,.1),q90=np.quantile(metric,.9),
                        median_error=np.median(abs(metric-gap)) if key!='rel' else np.nan))
        for lo,hi in [(140,230),(170,200),(200,230),(110,260)]:
            for key in tests[lo].columns:
                z = tests[hi][key]-tests[lo][key]
                shifts.append(dict(gap=gap,low=lo,high=hi,method=key,n=len(z),median=z.median(),
                         abs_median=abs(z).median(),p90=abs(z).quantile(.9),over3=(abs(z)>=3).mean()))
    pd.DataFrame(effects).to_csv(S/'vtr-filter.csv',index=False)
    pd.DataFrame(shifts).to_csv(S/'vtr-shift.csv',index=False)
    print(pd.DataFrame(shifts).query('gap==7 and low==140').round(3).to_string(index=False),flush=True)


def replay():
    # A sensitivity check only. These peaks were themselves estimated from the measured recordings.
    d = read('readers').query('path==0 and (ref<4 or cohort=="false_light")')
    blocks = []
    for i in d.number:
        frames = previous(i)
        u = frames[frames.use].dropna(subset=['f1','f2','f3']).copy()
        u = u[(u.f2-u.f1>180)&(u.f3-u.f2>180)]
        u['number'] = i
        blocks.append(u[['f0','f1','f2','f3','number']])
    tr = pd.concat(blocks,ignore_index=True)
    peaks = tr[['f1','f2','f3']].values
    peaks = np.c_[peaks,np.maximum(3500,peaks[:,2]+800)]
    rows = []
    for gap,bw in [(7.,1.),(3.,1.),(11.,1.),(7.,.7),(7.,1.4)]:
        results = series(tr.f0.values,peaks,gap,bw)
        results['number'] = tr.number
        for i,b in results.groupby('number'):
            r = d.loc[d.number==i].iloc[0]
            vals = b.median().to_dict()
            rows.append(dict(target=gap,bw=bw,cohort=r.cohort,code=r.code,n=len(b),**vals,
                       real=r.corrected12,simulated_bias=vals['lp16']-gap))
    df = pd.DataFrame(rows)
    df.to_csv(S/'filter-replay.csv',index=False)
    print(df.query('target==7 and bw==1').groupby('cohort')[['raw','lp16','rel','real']].median().round(2).to_string())


if __name__=='__main__':
    check_size()
    controls()
    replay()
