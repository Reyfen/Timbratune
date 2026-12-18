"""Independent acoustic checks on long paired speech, isolated sung vowels and teacher attempts.
No estimators are trained or calibrated here. EGG occupancy is a physical proxy only.
"""
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import io
import time
import zipfile
import numpy as np
import pandas as pd
import soundfile as sf
from source47 import source, D, FIELDS, ROOT, CACHE
from confidence_noise import degrade,seed
from acoustic import resample
from teachers import CHANGES
from grid import save
from vocalset import manifest,ARCHIVE

S = D/'study'
A = S/'external'
FILES = {'avid':ROOT/'avid/AVID.zip','vowel':ARCHIVE}
OPEN = {}
# Positive score means stronger contact / heavier hypothesis. No per-corpus sign selection.
CUES = dict(raw12=-1,lp12=-1,lp16=-1,lp20=-1,h1r=-1,h1raw=-1,tilt=1,comb=1,
            crest=1,rough=1,asym=1,consistency=1,h1_4=-1,h1_10=-1,h2_4=-1,frequency=1)


def worker(job):
    corpus,i,path,key,profile = job
    dest = A/f'{corpus}-{i}.npz'
    if dest.exists():
        with np.load(dest) as f:
            assert f['key']==key
        return i
    if corpus not in OPEN:
        OPEN[corpus] = zipfile.ZipFile(FILES[corpus])
    x,sr = sf.read(io.BytesIO(OPEN[corpus].read(path)),always_2d=True)
    x = resample(x.mean(1),sr,44100)
    v = np.ascontiguousarray(resample(x,44100),dtype=float)
    w = resample(degrade(x,'medium',seed(profile)%4,profile,key),44100)
    signals = [v,w]
    if corpus=='avid':
        signals += [v[:160000],v[-160000:]]
    values = []
    for z in signals:
        record = source(z)
        values.append([*record['vals'][:len(FIELDS)],record['frequency'],record['stable'].sum(),
                       record['valid'],len(z)/16000])
    save(dest,key=key,values=np.array(values))
    return i


def read(corpus,n):
    result = []
    for i in range(n):
        with np.load(A/f'{corpus}-{i}.npz') as raw:
            result.append(raw['values'])
    a = np.stack(result)
    assert np.isfinite(a).all() and (a[:,:,-1]>0).all()
    return [pd.DataFrame(block,columns=FIELDS+['frequency','count','valid','seconds']) for block in a.transpose(1,0,2)]


def rate(delta,truth):
    return (delta*truth>0)+.5*(delta==0)


def resample_stats(person,correct):
    grp = pd.Series(correct).groupby(person).agg(['sum','count'])
    if len(grp)<2:
        return np.nan,np.nan,np.nan
    boot = np.random.default_rng(3493).integers(0,len(grp),size=(4000,len(grp)))
    vals = grp['sum'].values[boot].sum(1)/grp['count'].values[boot].sum(1)
    return *np.quantile(vals,[.025,.975]),(grp['sum']/grp['count']).mean()


def avid(meta):
    data = read('avid',len(meta))
    assert np.max(abs(data[0].seconds-meta.seconds))<.001
    i,j = np.array([pair for _,d in meta.groupby(['who','session','para'])
                    for pair in combinations(d.index,2)]).T
    people = meta.who.values[i]
    gap = lambda u:u[i]-u[j]
    pitch = gap(12*np.log2(meta.pitch.values))
    results = []
    for label in ['c35','c50']:
        change = gap(meta[label].values)
        large = abs(change)>=.05
        stable = (meta.periodic.values[i]>.20)&(meta.periodic.values[j]>.20)
        conditions = dict(all=abs(change)>1.e-9,large=large,near=large&(abs(pitch)<=2),
                          opposite=large&(abs(pitch)>1)&(pitch*change<0),
                          reliable=large&stable,new_people=large&(people>30))
        for key,direction in CUES.items():
            for ix,path in enumerate(['full','simulated','first10','last10']):
                delta = direction*gap(data[ix][key].values)
                ok = rate(delta,change)
                for subgroup,use in conditions.items():
                    lo,hi,macro = resample_stats(people[use],ok[use])
                    results.append(dict(label=label,cue=key,path=path,subset=subgroup,
                        pairs=use.sum(),people=len(set(people[use])),right=ok[use].sum(),rate=ok[use].mean(),
                        lo=lo,hi=hi,macro=macro))
    pd.DataFrame(results).to_csv(S/'external-contact.csv',index=False)
    print('AVID',len(meta),'mean length',meta.seconds.mean(),'usable',[(b.valid.sum(),b['count'].median()) for b in data])
    repeat = []
    for key in CUES:
        err = lambda j:abs(data[j][key]-data[0][key])
        repeat.append(dict(cue=key,first=err(2).median(),last=err(3).median(),mic=err(1).median(),
                           halves=abs(data[2][key]-data[3][key]).median()))
    pd.DataFrame(repeat).to_csv(S/'external-repeat.csv',index=False)


def vowels(meta):
    data = read('vowel',len(meta))
    m = meta.copy()
    m['row'] = m.index
    a = m[m.tech=='breathy'].merge(m[m.tech=='straight'],on=['person','task'])
    i,j = a.row_x.values,a.row_y.values
    same = (a.vowel_x==a.vowel_y).values
    near = abs(12*np.log2(data[0].frequency.values[i]/data[0].frequency.values[j]))<=2
    results = []
    spread = []
    for key,direction in CUES.items():
        for path,z in enumerate(data):
            u = z[key].values
            change = direction*(u[j]-u[i])
            ok = rate(change,1.)
            span = pd.Series(u).groupby([m.person,m.task,m.tech]).agg(lambda v:v.max()-v.min())
            for tag,take in [('same',same),('other',~same),('same_near',same&near),('other_near',(~same)&near)]:
                lo,hi,macro = resample_stats(a.person.values[take],ok[take])
                results.append(dict(cue=key,path=path,subset=tag,pairs=take.sum(),
                   people=a.person[take].nunique(),right=ok[take].sum(),rate=ok[take].mean(),lo=lo,hi=hi,
                   macro=macro,delta=np.median(change[take]),span=span.median()))
            centered = z[key]-z[key].groupby([m.person,m.task,m.tech]).transform('mean')
            for vowel,v in centered.groupby(m.vowel):
                spread.append(dict(cue=key,path=path,vowel=vowel,offset=v.median(),n=len(v)))
    pd.DataFrame(results).to_csv(S/'external-vowels.csv',index=False)
    pd.DataFrame(spread).to_csv(S/'external-vowel-offsets.csv',index=False)
    print('Vowels',len(meta),'people',m.person.nunique(),'usable',[(b.valid.sum(),b['count'].median()) for b in data])


def teachers():
    data = np.load(CACHE/'examples.npz')['vals'].reshape(6,7,2,-1)
    results = []
    for key,direction in CUES.items():
        if key=='frequency':
            continue
        change = direction*np.diff(data[:,:,:,FIELDS.index(key)],axis=1).reshape(36,2)
        for tag in ['weight','pitch','resonance']:
            for j in range(2):
                v = change[np.tile(CHANGES,6)==tag,j]
                results.append(dict(cue=key,path=j,change=tag,n=len(v),positive=(v>0).sum(),
                    median=np.median(v),magnitude=np.median(abs(v)),first=(v[::2]>0).sum(),second=(v[1::2]>0).sum()))
    pd.DataFrame(results).to_csv(S/'external-teachers.csv',index=False)


def main():
    A.mkdir(exist_ok=True,parents=True)
    t = time.monotonic()
    v = manifest()
    b = pd.read_csv(ROOT/'avid-coverage.csv')
    jobs = [('vowel',i,r.path,r.path,r.person) for i,r in v.iterrows()]
    jobs += [('avid',i,'AVID/Repository 2/PARA/'+r.key,r.key,r.key) for i,r in b.iterrows()]
    with ProcessPoolExecutor(4) as pool:
        for i,k in enumerate(pool.map(worker,jobs)):
            if (i+1)%50==0:
                print(i+1,round(time.monotonic()-t,1),flush=True)
    teachers()
    vowels(v)
    avid(b)


if __name__=='__main__':
    main()
