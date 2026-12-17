"""Try to break the association of lower resonance with higher listener weight."""
import numpy as np
import pandas as pd
from common import BANDS,speech,kernel,weights,ridge,metrics
from data45 import ROOT,PREV,load,rules
from challenge45 import controls

def cells(s,score):
    y = np.digitize(score,BANDS)
    return ((s>=np.median(s))&(y==0)), ((s<np.median(s))&(y==2))


def nuisance(d):
    # First 18 EARS speakers only. Differential calibration needs no target
    # weight or speaker label for the 19 speakers evaluated below.
    v = controls('factorial')
    def design(x):
        p = x['pitch'][:,0]-np.log2(160)
        s = x['dsp'][:,1]
        return np.c_[p,s,p**2,p*s,s**2]
    h = design(v).reshape(37,27,-1)
    raw = rules(v)[:,0].reshape(37,27)
    diff = lambda a:(a-a.mean(1,keepdims=True))[:18].reshape(18*27,-1)
    beta = np.linalg.lstsq(diff(h),diff(raw),rcond=None)[0].ravel()
    rem = raw-h@beta
    rows = []
    for key,score in [('raw',raw),('adjusted',rem)]:
        z = score[18:].reshape(19,3,3,3)
        delta = z[:,:,:,2]-z[:,:,:,0]
        cross = z[:,:,2,2]-z[:,:,0,0]
        rows.append(dict(method=key,tilt=(delta>0).sum(),n=delta.size,
                         pitch_shift=np.median(abs(z[:,2]-z[:,0])),
                         resonance_shift=np.median(abs(z[:,:,2]-z[:,:,0])),
                         cross=(cross>0).sum(),n_cross=cross.size))
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    pd.DataFrame(rows).to_csv(ROOT/'nuisance.csv',index=False)
    return rules(d)[:,0]-design(d)@beta


def main():
    m,x,targets,groups = load()
    d = {k:v[:260] for k,v in x.items()}
    f,y,_,long,_ = speech()
    size = rules(d)[:,1]
    h = nuisance(d)
    w = y.repeat(2)
    result = {}
    for group in groups[:,:260]:
        for k in range(5):
            tr,te = np.flatnonzero(group!=k),np.flatnonzero(group==k)
            a = sum(kernel(f[key],tr) for key in ('aux','mel','cam'))/3
            source = kernel(f['source'],tr)
            base = .75*a+.25*source
            extra = kernel(h[:,None],tr)
            ref = weights(w[tr],long[tr//2])
            large,small = cells(size[tr[::2]],w[tr[::2]])
            rare = np.repeat(large|small,2)
            bins = np.digitize(w[tr],BANDS)*2+np.repeat(size[tr[::2]]>=np.median(size[tr[::2]]),2)
            counts = np.bincount(bins,minlength=6)
            freq = 1./(4.+counts[bins])
            freq *= np.where(long[tr//2],1.,.8)
            for name,gram in [('base',base),('signal',source),('adjust',.8*base+.2*extra)]:
                for key,mult in [('flat',ref),('double',ref*(1+rare)),('quad',ref*(1+3*rare)),
                                 ('equal',freq)]:
                    z = ridge(gram,tr,te,w[tr],mult/mult.mean())[:,0]
                    result.setdefault(name+'_'+key,np.zeros(260))[te] += z/len(groups)
            for key,score in [('pitch_compensated',h),('raw_rule',rules(d)[:,0])]:
                fit = np.polyfit(score[tr],w[tr],1)
                result.setdefault(key,np.zeros(260))[te] += np.polyval(fit,score[te])/len(groups)
    with np.load(PREV/'repeated.npz') as data:
        assert np.allclose(data['044'],result['base_flat'],atol=1.e-5)
        result['044_blend'] = data['blend_reduced']
    large,small = cells(size[::2],y)
    rare = large|small
    assert large.sum()==4 and small.sum()==7
    rows = []
    for mic in range(2):
        for name,v in result.items():
            p = v[mic::2]
            correct = np.digitize(p,BANDS)==np.digitize(y,BANDS)
            rows.append(dict(method=name,mic=mic,large_light=correct[large].sum(),small_heavy=correct[small].sum(),
                             n_rare=rare.sum(),others=correct[~rare].sum(),**metrics(y,p,long)))
    df = pd.DataFrame(rows)
    print(df[df.mic==0][['method','right','large_light','small_heavy','light','false_light','opposite','mae']].round(3).to_string(index=False))
    df.to_csv(ROOT/'balance.csv',index=False)
    np.savez(ROOT/'balance.npz',**result)


if __name__=='__main__':
    main()
