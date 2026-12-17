"""Aggregate only out-of-sample predictions. No fitted thresholds in the report."""
from pathlib import Path
import csv
import json
import io
import zipfile
import os
import numpy as np
from models import STAGES
from dataset import split

HEADS=STAGES[2:]
RANGES=['very light','light','middle','heavy','very heavy']
MICS=['USB','relay','headset','webcam']


def write_csv(p,rows):
    with open(p,'w',encoding='utf-8',newline='') as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def check_predictions(blob,d,fold):
    with np.load(io.BytesIO(blob),allow_pickle=False) as npz:
        record={k:npz[k] for k in ['index',*HEADS]}
    test,private=split(d,fold)[2:]
    ids=record['index']
    if not np.array_equal(ids,np.r_[test,private]):
        raise ValueError('Different holdout data')
    for key in HEADS:
        m=record[key]
        if (m.shape!=(len(ids),6) or not np.isfinite(m).all() or m.min()<0 or m.max()>1
                or not np.allclose(m[:,:5].sum(1),1,atol=1.e-5)):
            raise ValueError('Invalid model output')
    return record


def rate(d,ids,y):
    # Compare complete songs within the same singer. Ignore listener ties.
    a,b=np.triu_indices(len(ids),1)
    i,j=ids[a],ids[b]
    keep=d['person'][i]==d['person'][j]
    gap=9*(d['y'][i]-d['y'][j])
    ok=gap*(y[i]-y[j])>0
    use=keep&(abs(gap)>1e-5)
    big=keep&(abs(gap)>=1-1.e-5)
    return dict(correct=int(ok[use].sum()),pairs=int(use.sum()),large_wrong=int((~ok[big]).sum()),
                large_pairs=int(big.sum()))


def tt_scores(d,ids,y):
    groups=np.full((8,4),np.nan)
    groups[d['take'][ids],d['device'][ids]]=y[ids]
    assert np.isfinite(groups).all()
    expected=(groups[4:6,None,:]>groups[None,:4,:]).sum(axis=(0,1))
    i,j=np.triu_indices(8,1)
    signs=np.sign(groups[i]-groups[j])
    consistent=((signs==signs[:,:1]).all(1)&(signs[:,0]!=0)).sum()
    return dict(correct=int(expected.sum()),**dict(zip(MICS,expected.tolist())),consistent=int(consistent))


def report(records,d,plan,out):
    out.mkdir(exist_ok=True,parents=True)
    total={k:np.zeros((len(d['y']),6),float) for k in HEADS}
    count=np.zeros(len(d['y']),int)
    for job,r in records.items():
        ids=r['index']
        count[ids]+=1
        for key in HEADS:
            total[key][ids]+=r[key]
    selected=np.flatnonzero(count)
    # Every test record receives one prediction per completed seed of its fold.
    # Average TT over all available models, never duplicate observations.
    for k in HEADS:
        total[k][selected]/=count[selected,None]
    rated=selected[d['source'][selected]<2]
    tt=selected[d['source'][selected]==2]
    rows=[]
    rank=[]
    microphones=[]
    ranges=[]
    predictions=[]
    thresholds=np.asarray(plan['thresholds'])
    cost=np.asarray(plan['cost'])
    true=np.digitize(d['y'].astype(float).round(6),thresholds)
    for method in ('v032','v040',*HEADS):
        scores=total[method][:,5] if method in HEADS else d[method]
        microphones.append(dict(method=method,**tt_scores(d,tt,scores)))
        for path,label in ((0,'original'),(1,'simulated')):
            if path==1 and method=='v032':
                continue
            use=rated[d['device'][rated]==path]
            songs=use[d['source'][use]==0]
            rank.append(dict(method=method,path=label,**rate(d,songs,scores)))
            if method not in HEADS:
                continue
            pred=total[method][:,:5]
            choice=pred.argmax(1)
            for name,subset in [('songs',songs),('speech_10s_plus',use[(d['source'][use]==1)&(d['seconds'][use]>=10)]),
                                ('speech_all',use[d['source'][use]==1])]:
                if not len(subset):
                    continue
                actual,guess=true[subset],choice[subset]
                dist=abs(actual-guess)
                confidence=pred[subset].max(1)
                exact=dist==0
                rows.append(dict(method=method,path=label,subset=name,n=len(actual),
                    exact=int(exact.sum()),two_or_more_off=int((dist>=2).sum()),
                    cost=round(cost[actual,guess].mean(),5),
                    abs_rating_error=round(abs(scores[subset]-d['y'][subset]).mean()*(9 if name=='songs' else 6),5),
                    high_confidence=int((confidence>=.8).sum()),
                    high_confidence_wrong=int(((confidence>=.8)&~exact).sum())))
                for a in range(5):
                    ranges.append(dict(method=method,path=label,subset=name,actual=RANGES[a],
                                   **dict(zip(RANGES,np.bincount(guess[actual==a],minlength=5).tolist()))))
        if method in HEADS:
            for i in selected:
                predictions.append(dict(method=method,index=int(i),fold=int(d['fold'][i]),n_models=int(count[i]),
                    source=['song','speech','TT'][d['source'][i]],take=int(d['take'][i]),device=int(d['device'][i]),
                    seconds=round(float(d['seconds'][i]),2),prediction=RANGES[choice[i]],
                    **dict(zip([*RANGES,'score'],np.round(total[method][i],6).tolist()))))
    write_csv(out/'ranges.csv',rows)
    write_csv(out/'confusion.csv',ranges)
    write_csv(out/'direction.csv',rank)
    write_csv(out/'microphones.csv',microphones)
    write_csv(out/'predictions.csv',predictions)
    lines=['TIMBRATUNE    0.4.2    /    RESEARCH ONLY','',
           f'{len(records)} completed jobs. {len(rated)//2} unique rated recordings. TT is always held out.',
           'Folds included   '+str(sorted(set(d['fold'][rated].tolist()))),
           'Five provisional bands of listener thickness. No gender labels.',
           'Range errors use the highest probability band. Pair order uses the separate continuous output.',
           'Miss by 2+ means at least two bands away. Lower is better.','',
           'ORIGINALS    Correct range      Miss by 2+       Mean absolute rating error']
    for r in rows:
        if r['path']=='original':
            lines.append(f"{r['method']:12} {r['subset']:16} {r['exact']:3}/{r['n']:<3}    {r['two_or_more_off']:3}/{r['n']:<3}     {r['abs_rating_error']:.3f}")
    lines+=['','SIMULATED MIC    Correct range      Miss by 2+       Mean absolute rating error']
    for r in rows:
        if r['path']=='simulated':
            lines.append(f"{r['method']:12} {r['subset']:16} {r['exact']:3}/{r['n']:<3}    {r['two_or_more_off']:3}/{r['n']:<3}     {r['abs_rating_error']:.3f}")
    lines+=['','SONGS    Correct order / non-tied     Wrong order / large listener gaps']
    for r in rank:
        lines.append(f"{r['method']:12} {r['path']:12} {r['correct']:3}/{r['pairs']:<3}    {r['large_wrong']:3}/{r['large_pairs']}")
    lines+=['','TT    Intent order / 32      Four-mic agreement / 28',
            'Intent labels are approximate. Both tests reuse the same recordings.']
    for r in microphones:
        lines.append(f"{r['method']:12} {r['correct']:2}/32   {r['consistent']:2}/28")
    lines+=['','Scores are exploratory. Use the pooled five-fold report for comparisons.',
            'See ranges.csv, confusion.csv, microphones.csv and direction.csv for detail.']
    (out/'RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')


def export(folder,who,identity,ids,report_dir,d):
    tmp=folder/('RETURN-'+who+'.tmp')
    target=tmp.with_suffix('.zip')
    jobs={}
    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=2) as z:
        for name,(fold,seed) in ids.items():
            task=folder/'jobs'/name
            check_predictions((task/'heldout.npz').read_bytes(),d,fold)
            jobs[name]=[fold,seed]
            files=['complete.json','heldout.npz','norm.pt']+[k+ext for k in STAGES for ext in ('.pt','.json')]
            for filename in files:
                z.write(task/filename,'jobs/'+name+'/'+filename)
        for f in report_dir.iterdir():
            if f.suffix in ('.csv','.txt'):
                z.write(f,'report/'+f.name)
        z.writestr('index.json',json.dumps({'id':identity,'jobs':jobs},indent=2))
    os.replace(tmp,target)
    return target


def combine(paths,identity,d,allowed):
    # Receive numbers only. No extraction, code execution or loading external weights.
    results={}
    for path in paths:
        with zipfile.ZipFile(path) as z:
            meta=json.loads(z.read('index.json'))
            if meta['id']!=identity:
                raise ValueError(f'Incompatible result bundle {path.name}')
            for name,values in meta['jobs'].items():
                if name not in allowed or list(allowed[name])!=values or name in results:
                    raise ValueError(f'Unexpected or duplicate result {name}')
                blob=z.read('jobs/'+name+'/heldout.npz')
                results[name]=check_predictions(blob,d,values[0])
    if set(results)!=set(allowed):
        raise ValueError(f'Missing jobs {sorted(set(allowed)-set(results))}')
    return results
