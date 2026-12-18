"""Compare continuous fits, side experts and training-only choices on locked speaker folds."""
from itertools import product
from collections import namedtuple
import numpy as np
import pandas as pd
from scipy.special import expit
from panel47 import (OUT, KEEP, REMOVED, LEVELS, SEPARATE, SETTINGS, K, R, DEST,
                     plan, objective, load, save)
from sweep47 import MODEL, PANEL, DEEP

GRADE = (3,3,0)
BLOCK = plan()[:,KEEP]
Pred = namedtuple('Pred','outer inner replay')
PAIRS = {
    'ordinary': ('k-a-ordinary','n-h-ordinary'),
    'density': ('k-a-density','n-h-density'),
    'duration': ('k-a-duration','n-h-duration'),
    'stable': ('k-stable-density','n-stable-density'),
    'source': ('k-sh-density','n-sh-density'),
}
# Left expert is for light evidence. Use the same gate for each experiment.
SPLITS = [('ordinary','ordinary'),('density','density'),('stable','stable'),('source','source'),
          ('source','density'),('density','source'),('stable','density'),('density','stable'),
          ('source','ordinary'),('ordinary','source'),('stable','ordinary'),('ordinary','stable'),
          ('n-h-density','k-a-density'),('k-a-density','n-h-density'),
          ('k-sh-density','n-h-density'),('n-h-density','k-sh-density')]


def read_models():
    data = {}
    for name in PANEL:
        with np.load(MODEL/(name+'.npz')) as file:
            assert np.array_equal(file['train'],KEEP)
            keys = SEPARATE if name in DEEP else SETTINGS
            assert np.array_equal(file['settings'],keys)
            outer,inner,replay = (file[k] for k in Pred._fields)
            ok = BLOCK[:,None,:]!=np.arange(K)[None,:,None]
            assert (np.isnan(inner)==~ok[None,:,:,:,None]).all()
            assert np.isfinite(outer).all() and np.isfinite(replay).all()
            for key,x,v,t in zip(keys,outer,inner,replay):
                data[name,*key] = Pred(x,v,t)
    return data


def recipes(data):
    for (name,a,b,side),pred in list(data.items()):
        group = 'tilt' if side else 'base' if a==b else 'mixed'
        yield (group,name,a,b,side),pred
    for name,(u,v) in PAIRS.items():
        for a,b,side in (SETTINGS if name=='duration' else SEPARATE):
            p = Pred(*[(x+y)*.5 for x,y in zip(data[u,a,b,side],data[v,a,b,side])])
            data[name,a,b,side] = p
            yield ('tilt' if side else 'pair',name,a,b,side),p
    gate = [expit((4-x)/.35) for x in data['density',1,1,0]]
    for left,right in SPLITS:
        for i,j in product(LEVELS,repeat=2):
            for kind,s in [('specialist',1),('feature',0)]:
                if not s and left==right and i==j:
                    continue
                l,r = data[left,i,i,-s],data[right,j,j,s]
                p = Pred(*[g*x+(1-g)*y for g,x,y in zip(gate,l,r)])
                yield (kind,left+'~'+right,i,j,0),p


def title(key):
    group,name,a,b,side = key
    return f'{group}/{name}/{a}-{b}'+({-1:'/L',0:'',1:'/H'}[side])


def nested(names,risk,all_cost,rows):
    """Select separately for each outer block. All 25 test speakers share that choice."""
    inner = np.stack([risk[n] for n in names])
    pick = np.asarray(names)[inner.argmin(0)]
    held = pick[np.arange(R)[:,None],BLOCK]
    p = np.full((R,len(KEEP),52),np.nan,dtype='f')
    for key in np.unique(held):
        mask = held==key
        p[mask] = rows[key].outer[mask]
    assert np.isfinite(p).all()
    # Full-data recommendation comes only from eligible cross-validation predictions.
    winner = min(names,key=all_cost.get)
    return Pred(p,None,rows[winner].replay),pick,winner


def references():
    v,_ = load()
    y = v[KEEP].mean(1)
    info = pd.read_csv(DEST/'readings.csv').query('path==0').iloc[KEEP]
    np.testing.assert_array_equal(y,info.ref)
    return y,info.seconds.to_numpy()>=10


def comparison(q,y,long):
    p = q.outer.mean(0,dtype=float)
    a = p[:,:2]
    error = a-y[:,None]
    inward = error*np.sign(4-y[:,None])
    gap = abs(error)
    light,heavy = y<3.4,y>=4.6
    mid = ~(light|heavy)
    near = mid&(y<4)
    ext = light|heavy
    # Training labels have 0.25-point resolution. These cutoffs only describe the errors.
    scores = objective(a,y[:,None],GRADE)
    impact = np.diff(q.replay[-84:].reshape(6,7,2),axis=1)
    def ahead(u,v):
        delta = a[u,None,:]-a[None,v,:]
        return ((delta<0)+.5*(delta==0)).mean()
    def cost(u):
        return objective(p[:,u],y[:,None],GRADE).mean()
    res = dict(cost=scores.mean(),mae=gap.mean(),rmse=np.sqrt((error**2).mean()),
               long_mae=gap[long].mean(),long_cost=scores[long].mean(),neutral_mae=gap[y==4].mean(),
               p90=np.quantile(gap,.9),big=(gap>1).sum(),severe=(gap>1.5).sum(),
               inward=inward[ext].mean(),pulled=(inward[ext]>.125).sum(),
               overshot=(inward[ext]<-.125).sum(),wide=(inward[ext]<-.5).sum(),
               flipped=(((a[light]>=4).sum()+(a[heavy]<=4).sum())),
               light_mid=ahead(light,near),mid_heavy=ahead(mid&(y>4),heavy),
               mic_gap=abs(a[:,0]-a[:,1]).mean(),
               room_cost=cost(slice(15,25)),angle_cost=cost(slice(34,52)),
               room_shift=abs(p[:,15:25]-p[:,:1]).mean(),angle_shift=abs(p[:,34:]-p[:,:1]).mean(),
               close=abs(p[:,4]-a[:,0]).mean(),pop=abs(p[:,5]-a[:,0]).mean(),
               moved_pitch=abs(p[:,26:28]-p[:,25:26]).mean(),
               moved_tract=abs(p[:,29:31]-p[:,25:26]).mean(),
               weight_step=np.median(impact[:,[2,5]]),
               pitch_step=np.median(abs(impact[:,[1,3]])),size_step=np.median(abs(impact[:,[0,4]])),
               repeat_sd=q.outer[:,:,:2].std(0).mean(),
               repeat_cost=objective(q.outer[:,:,:2],y[None,:,None],GRADE).mean())
    for name,mask in [('light',light),('heavy',heavy),('mid',mid)]:
        res.update({name+'_cost':scores[mask].mean(),name+'_mae':gap[mask].mean(),
                    name+'_bias':inward[mask].mean()})
    for j,key in enumerate(['clean','mic']):
        z = a[:,j]
        res.update({key+'_cost':scores[:,j].mean(),key+'_mae':gap[:,j].mean(),
                    key+'_light':(z[light]<3.4).sum(),key+'_heavy':(z[heavy]>=4.6).sum(),
                    key+'_false_l':(z[mid]<3.4).sum(),key+'_false_h':(z[mid]>=4.6).sum(),
                    key+'_big':(gap[:,j]>1).sum(),key+'_steps':(impact[:,[2,5],j]>0).sum()})
    return res


def outcomes(pred,y):
    a = pred.outer.mean(0,dtype=float)[:,:2]
    return np.stack([objective(a,y[:,None],GRADE).mean(1),abs(a-y[:,None]).mean(1)])


def intervals(rows,y):
    # Shared 20,000 draws across candidates. Count each speaker once, channels stay paired.
    draws = np.random.default_rng(4705).multinomial(len(y),np.ones(len(y))/len(y),size=20000)/len(y)
    chosen = [key for key in rows if key.startswith(('nested/','pair/','earlier/','specialist/'))]
    values = np.stack([outcomes(rows[key],y) for key in chosen])
    records = []
    for base in ['earlier/046','pair/ordinary/1-1','pair/density/1-1','pair/ordinary/5-5',
                 'pair/density/5-5','nested/pair','nested/shared']:
        delta = values-values[chosen.index(base)]
        for col,what in enumerate(['cost','mae']):
            ci = np.quantile(delta[:,col]@draws.T,[.025,.975],axis=1)
            for key,avg,lo,hi in zip(chosen,delta[:,col].mean(1),*ci):
                records.append((key,base,what,avg,lo,hi))
    pd.DataFrame(records,columns=['id','reference','metric','delta','low','high']).to_csv(
        OUT/'intervals.csv',index=False)


def evaluate():
    y,long = references()
    data = read_models()
    rows,metadata,risk,all_cost = {},{},{},{}
    for key,p in recipes(data):
        name = title(key)
        assert name not in rows
        metadata[name] = key
        rows[name] = p
        val = objective(p.inner,y[None,None,:,None],GRADE)
        assert (np.isfinite(val).sum(axis=(2,3))==200).all()
        risk[name] = np.nanmean(val,axis=(2,3))
        all_cost[name] = outcomes(p,y)[0].mean()
    print(len(rows),'fixed alternatives',flush=True)
    groups = {}
    for g in ['base','mixed','pair','specialist','feature']:
        groups[g] = [n for n,(kind,*_) in metadata.items() if kind==g]
    groups['shared'] = groups['base']+groups['mixed']+groups['pair']
    groups['split'] = groups['feature']+groups['specialist']
    groups['pool'] = groups['shared']+groups['split']
    groups['symmetric'] = [n for n in groups['shared'] if metadata[n][2]==metadata[n][3]]
    groups['paired-grid'] = [n for n in groups['pair'] if metadata[n][1] in ('ordinary','density')]
    groups['paired-equal'] = [n for n in groups['paired-grid'] if metadata[n][2]==metadata[n][3]]
    for r in LEVELS:
        groups[f'shared-{r}'] = [n for n in groups['symmetric'] if metadata[n][2]==r]
        groups[f'split-{r}'] = [n for n in groups['split'] if metadata[n][2:4]==(r,r)]
    choices = []
    for label,group in groups.items():
        name = 'nested/'+label
        rows[name],picks,winner = nested(group,risk,all_cost,rows)
        metadata[name] = ('nested',label,0,0,0)
        for (r,k),choice in np.ndenumerate(picks):
            choices.append((name,len(group),r,k,choice,risk[choice][r,k],winner))
    pd.DataFrame(choices,columns=['id','n','repeat','fold','picked','inner_score','full_fit']).to_csv(
        OUT/'choices.csv',index=False)
    with np.load(OUT/'previous.npz') as prev:
        assert np.array_equal(prev['train'],KEEP)
        for code,outer,replay in zip(['044','046'],prev['outer'],prev['replay']):
            rows['earlier/'+code] = Pred(outer,None,replay)
            metadata['earlier/'+code] = ('earlier',code,0,0,0)
    metrics = pd.DataFrame([dict(id=n,kind=kind,model=model,light=a,heavy=b,side=side,
                                 **comparison(rows[n],y,long))
                            for n,(kind,model,a,b,side) in metadata.items()])
    metrics.to_csv(OUT/'results.csv',index=False)
    intervals(rows,y)
    save(OUT/'predictions.npz',names=np.array(list(rows)),y=y,long=long,kept=KEEP,removed=REMOVED,
         pred=np.stack([p.outer.mean(0,dtype=float) for p in rows.values()]),
         replay=np.stack([p.replay for p in rows.values()]),
         by_rep=np.stack([p.outer[:,:,:2] for p in rows.values()]))
    print('All rows:',len(rows),'reporting',len(y),'readers,',long.sum(),'long')
    print(metrics[metrics.kind=='base'].groupby('light')[['cost','mae','inward','big']].mean())
    print(metrics.groupby('kind').cost.min())


if __name__=='__main__':
    evaluate()
