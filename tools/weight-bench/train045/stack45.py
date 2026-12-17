"""Only out-of-sample intermediate scores enter later stages."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import torch

from common import speech,kernel,weights,ridge,metrics
from data45 import ROOT,PREV,BLOCKS,FOCUS,load,inputs,rules
from net45 import batch


def panels(x,y,group,device):
    # For each outer fold, predict the other four using models that did not
    # see either the outer block or their own block. Each pair serves twice.
    groups = [(i,) for i in range(5)]+list(combinations(range(5),2))
    train = np.array([~np.isin(group,t) for t in groups])
    full = {}
    for j,key in [(0,'weight'),(2,'impression')]:
        z = inputs(x,FOCUS[key])[:260]
        pred = batch(z,y[:,j:j+1],train,device,(160,64),45012+j)[:,:,0]
        matrix = np.full((5,len(group)),np.nan)
        for i,k in enumerate(groups):
            for outer in k:
                part = k[-1] if outer==k[0] else k[0]
                select = group==part
                assert not train[i,select].any() and not train[i,group==outer].any()
                matrix[outer,select] = pred[i,select]
        assert np.isfinite(matrix).all()
        full[key] = matrix
    return full


def project(x,y,tr,te):
    z = ((x-x[tr].mean(0))/x[tr].std(0).clip(1.e-6)).clip(-4,4)
    h = z[tr]
    return y[tr].mean()+z[te]@np.linalg.solve(h.T@h+.1*len(tr)*np.eye(z.shape[1]),h.T@(y[tr]-y[tr].mean()))


def main():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(2)
    if device=='cuda':
        torch.cuda.set_per_process_memory_fraction(.25)
    m,x,targets,groups = load()
    f,y,g,long,folds = speech()
    y = y.repeat(2)
    g = g.repeat(2)
    assert np.array_equal(groups[0,:260],folds.repeat(2))
    # Size, contact and breath models have no labels from this corpus. Their
    # training and normalization used only VTR, PTDB and PVQD respectively.
    with np.load(ROOT/'networks.npz') as data:
        s = data['solo'][:260,1]
        b = data['solo'][:260,3]
        c = data['focus'][:260,4]
    dsp = rules(x)[:260]
    pitch = x['pitch'][:260,0]
    var = x['pitch'][:260,1]
    direct = {'pitch':-pitch,'size':dsp[:,1],'pitch + size':dsp[:,2],
              'pitch + size + harmonic':dsp[:,2]+dsp[:,0]/40,
              'harmonic':dsp[:,0],'air noise':dsp[:,3]}
    analog = []
    for mic in range(2):
        for key,z in direct.items():
            analog.append(dict(method=key,mic=mic,gender_rho=spearmanr(g[mic::2],z[mic::2]).statistic,
                               weight_rho=spearmanr(y[mic::2],z[mic::2]).statistic))
    pd.DataFrame(analog).to_csv(ROOT/'analytic.csv',index=False)
    print(pd.DataFrame(analog).round(3).to_string(index=False))
    estimates,impressions = {},{}
    for r,group in enumerate(groups[:,:260]):
        stages = panels(x,targets[:260],group,device)
        for k in range(5):
            tr,te = np.flatnonzero(group!=k),np.flatnonzero(group==k)
            sg = stages['impression'][k]
            sw = stages['weight'][k]
            # Test the proposed cue hierarchy. All rows except oracle_W use
            # only measurements or learned predictions at inference time.
            checks = dict(P=pitch[:,None],S=s[:,None],W=sw[:,None],SW=np.c_[s,sw],
                          PS=np.c_[pitch,s],PSW=np.c_[pitch,s,sw],PSWV=np.c_[pitch,s,sw,var],
                          PSWVBC=np.c_[pitch,s,sw,var,b,c],oracle_W=np.c_[pitch,s,y])
            for label,a in checks.items():
                impressions.setdefault(label,np.zeros(len(y)))[te] += project(a,g,tr,te)/len(groups)
            A = sum(kernel(f[n],tr) for n in ('aux','mel','cam'))/3
            source = kernel(f['source'],tr)
            cues = dict(S=s[:,None],B=b[:,None],C=c[:,None],rule_C=dsp[:,4:5],G=sg[:,None],
                        no_G=np.c_[s,b,c],all_four=np.c_[s,b,c,sg],rule_four=dsp[:,1:],
                        mixed=np.c_[s,b,dsp[:,4],sg],PSG=np.c_[pitch,s,sg])
            base = .75*A+.25*source
            trials = {'043':A,'044':base,'signal_only':source}
            for label,a in cues.items():
                K = kernel(a,tr)
                trials['add_'+label] = .8*base+.2*K
                if label in ['no_G','all_four','rule_four','mixed','PSG']:
                    trials['source_'+label] = .6*source+.4*K
            w = weights(y[tr],long[tr//2])
            for label,a in trials.items():
                p = ridge(a,tr,te,y[tr],w)[:,0]
                estimates.setdefault(label,np.zeros(len(y)))[te] += p/len(groups)
        print('split',r+1,flush=True)
    with np.load(PREV/'repeated.npz') as old:
        assert np.allclose(old['043'],estimates['043'],atol=1.e-5)
        assert np.allclose(old['044'],estimates['044'],atol=1.e-5)
        estimates['044_blend'] = old['blend_reduced']
    np.savez(ROOT/'stack.npz',**estimates)
    rows,aux = [],[]
    for mic in range(2):
        for label,z in estimates.items():
            rows.append(dict(method=label,mic=mic,**metrics(y[mic::2],z[mic::2],long)))
        for label,z in impressions.items():
            aux.append(dict(method=label,mic=mic,mae=abs(g-z)[mic::2].mean(),
                            rho=spearmanr(z[mic::2],g[mic::2]).statistic))
    for label,records in [('stack',rows),('impression',aux)]:
        df = pd.DataFrame(records)
        df.to_csv(ROOT/(label+'.csv'),index=False,float_format='%.6f')
        print(df[df.mic==0].round(3).to_string(index=False))


if __name__=='__main__':
    main()
