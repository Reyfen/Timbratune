"""Does harmonic contrast track local differences in electrical contact after matching pitch?
Use archived six-cycle spectra from pulses.py. No feature or listener model is fitted.
"""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from cohorts47 import S
from grid import ROOT


def paired_files(source):
    if source=='avid':
        d = pd.read_csv(ROOT/'avid-coverage.csv')
        for (person,_,_),g in d.groupby(['who','session','para']):
            for one,two in combinations(g.key,2):
                yield str(person),one+'.npz',two+'.npz'
    else:
        people = {}
        for file in sorted((ROOT/'pulses/ptdb').glob('*.npz'),key=lambda f:int(f.stem)):
            with np.load(file) as raw:
                people.setdefault(str(raw['person']),[]).append(file.name)
        for who,files in people.items():
            for one,two in zip(files[::2],files[1::2]):
                yield who,one,two


def frames(source,name,j):
    with np.load(ROOT/'pulses'/source/name) as f:
        x = f[f'tab{j}'].astype(float)
        y = f[f'labels{j}'].astype(float)
        assert x.shape==(len(y),86)
        assert source!='avid' or str(f['key'])==name[:-4]
    # Preserve the cached EGG-cycle validity check and acoustic periodicity.
    keep = (y[:,0]>0)&(x[:,60]>.80)
    x,y = x[keep],y[keep]
    assert np.allclose(x[:,:12],x[:,61:73]+x[:,73:85],atol=2.e-5)
    upper = x[:,75:85]
    return (12*x[:,85],upper-upper.mean(1,keepdims=True),
            np.c_[y[:,1:3],x[:,0]-x[:,1],x[:,61]-x[:,62],x[:,0]-x[:,2:4].mean(1),
                  x[:,12:24].mean(1),x[:,85]*12])


def matches(a,b,restriction):
    f = abs(a[0][:,None]-b[0])
    env = cdist(a[1],b[1])/np.sqrt(10)
    bad = f>.5
    cost = f/.5
    if restriction:
        cost = cost+env/4
        bad |= env>4
    i,j = linear_sum_assignment(np.where(bad,1.e5,cost))
    use = ~bad[i,j]
    i,j = i[use],j[use]
    return a[2][i]-b[2][j],env[i,j]


def compare(source,mic,restrict):
    cache = {}
    rows = []
    for k,(who,left,right) in enumerate(paired_files(source)):
        for path in [left,right]:
            if path not in cache:
                cache[path] = frames(source,path,mic)
        data,dist = matches(cache[left],cache[right],restrict)
        if not len(data):
            continue
        rows.append(np.c_[np.full(len(data),k),data,dist])
    tab = pd.DataFrame(np.vstack(rows),columns=['pair','c35','c50','adjusted','raw','h134','comb','pitch','envelope'])
    people = [who for who,_,_ in paired_files(source)]
    tab['person'] = np.asarray(people)[tab.pair.astype(int)]
    summary = []
    for label in ['c35','c50']:
        for threshold in [.05,.10,.15]:
            take = tab[abs(tab[label])>=threshold]
            for cue in ['adjusted','raw','h134','comb','pitch']:
                direction = 1 if cue in ['comb','pitch'] else -1
                delta = np.sign(take[cue])*direction
                truth = np.sign(take[label])
                # Exact mean concordance if the frame deltas were shuffled inside
                # each recording pair. Retains the overall between-take association.
                score = .5+.5*delta*truth
                ctrl = .5+.5*delta.groupby(take.pair).transform('mean')*truth
                part = pd.DataFrame(dict(person=take.person,score=score,ctrl=ctrl,net=score-ctrl))
                averages = part.groupby('person').mean()
                rng = np.random.default_rng(451731)
                sample = rng.integers(0,len(averages),size=(3000,len(averages)))
                lo,hi = np.quantile(averages.score.values[sample].mean(1),[.025,.975])
                l,h = np.quantile(averages.net.values[sample].mean(1),[.025,.975])
                summary.append(dict(source=source,mic=mic,method='pitch_shape' if restrict else 'pitch',
                   threshold=threshold,label=label,cue=cue,people=len(averages),pairs=take.pair.nunique(),
                   windows=len(take),pitch=abs(take.pitch).median(),shape=take.envelope.median(),raw_rate=score.mean(),
                   rate=averages.score.mean(),lo=lo,hi=hi,control=averages.ctrl.mean(),gain=averages.net.mean(),
                   gain_low=l,gain_high=h))
    return summary


def main():
    report = []
    for source in ['avid','ptdb']:
        for mic in [0,1]:
            for restrict in [False,True]:
                report += compare(source,mic,restrict)
    d = pd.DataFrame(report)
    d.to_csv(S/'local-contact.csv',index=False)
    print(d.query("mic==0 and threshold==.10 and cue=='adjusted'").round(3).to_string(index=False))


if __name__=='__main__':
    main()
