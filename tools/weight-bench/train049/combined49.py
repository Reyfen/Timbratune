"""Exploratory duration blends, paired uncertainty and simultaneous microphone diagnostics."""
import numpy as np
import pandas as pd
from scipy.special import expit
from panel47 import inputs,KEEP,objective
from gates48 import GRADE
from time49 import DIR,OLD,read,rated,save
from assess48 import actual,controls,teacher
from phase49 import PRIMARY,fit,predict,PATH,R,K
from panel47 import IX
from bias49 import paired

ALTS = ['phase-1-0',PRIMARY,'raw-1-1','phase-0.25-0.25']
NAMES = ['three-way','duration',*ALTS,*['duration+'+s for s in ALTS]]
LEAD = 'duration+phase-0.25-0.25'
ADJUSTED = 'duration+adjusted-phase'
NAMES.append(ADJUSTED)
SPEC = ('phase',.25,.25)


def terms(f0,mu,sd):
    z = ((f0-mu)/sd).clip(-4,4)
    return np.stack([np.ones_like(z),z,z*z],axis=-1)


def model(x,f0,residual):
    mu,sd = f0[:,:2].mean(),f0[:,:2].std().clip(1.e-6)
    design = terms(f0,mu,sd)
    h = design[:,:2].reshape(-1,3)
    trend = np.linalg.solve(h.T@h+.1*np.eye(3),h.T@x[:,:2].reshape(-1,86))
    return dict(pitch_mu=mu,pitch_sd=sd,trend=trend,**fit(x-design@trend,residual,*SPEC))


def adjusted(x,f0,p,params):
    h = terms(f0,params['pitch_mu'],params['pitch_sd'])
    return predict(x-h@params['trend'],p,params)


def deconfound(stack,raw):
    x = np.concatenate([read(DIR/f'{part}/rated.npz')['x'] for part in ['pulse','edits']],axis=1)
    f0 = raw['a'][IX[KEEP][:,PATH],0]
    values = np.full((R,len(KEEP),len(PATH)),np.nan)
    for r in range(R):
        for k in range(K):
            test = stack['blocks'][r]==k
            residual = stack['y'][~test,None]-stack['inner'][r,k,~test].mean(-1,dtype=float)
            params = model(x[~test],f0[~test],residual)
            p = stack['outer'][r,test][:,PATH].mean(-1,dtype=float)
            values[r,test] = adjusted(x[test],f0[test],p,params)
    assert np.isfinite(values).all()
    residual = stack['y'][:,None]-stack['outer'][:,:,:2].mean((0,3),dtype=float)
    params = model(x,f0,residual)
    save(DIR/'adjusted-fit.npz',train=KEEP,**params)
    save(DIR/'lead-fit.npz',train=KEEP,**fit(x,residual,*SPEC))
    return values.mean(0),params


def mix(phase,even,seconds):
    weight = expit((np.minimum(20,seconds)-10)/2)
    return (1-weight)*phase+weight*even


def blends(phase,even,seconds,keys):
    candidates = phase[[keys.index(key) for key in ALTS]]
    return np.concatenate([phase[:1],mix(phase[:1],even,seconds),candidates,mix(candidates,even,seconds)])


def comparisons(private):
    stack = read(OLD/'stack.npz')
    pulse = read(DIR/'phase.npz')
    methods = list(pulse['methods'])
    y = stack['y']
    raw = inputs()
    seconds = raw['seconds'][KEEP]
    corrected,params = deconfound(stack,raw)
    np.testing.assert_array_equal(seconds>=10,stack['long'])
    even = stack['outer'][:,:,pulse['paths'],2].mean(0,dtype=float)
    values = blends(pulse['p'],even,seconds[:,None],methods)
    values = np.concatenate([values,mix(corrected,even,seconds[:,None])[None]])
    prev = read(OLD/'scores.npz')
    for i,method in enumerate(['all','duration']):
        expected = prev['outer'][list(prev['methods']).index(method)].mean(0,dtype=float)
        np.testing.assert_allclose(values[i],expected[:,pulse['paths']],atol=2.e-6)
    cols = {'teacher':'external','ears':'ears'}
    if private:
        cols['tt'] = 'matched'
    extras = {}
    for key,file in cols.items():
        data = read(OLD/(file+'.npz'))
        ctx = data['context']
        if key=='teacher':
            ctx = ctx[-84:]
        if key=='tt':
            ctx = ctx.reshape(8,5,4,25)[:,1].reshape(-1,25)
        np.testing.assert_allclose(ctx[:,:3].mean(1),pulse[key][0],atol=1.e-6)
        extras[key] = blends(pulse[key],ctx[:,2],np.expm1(ctx[:,6]),methods)
        x = read(DIR/f'pulse/{key}.npz')['x'].reshape(-1,86)
        corrected = adjusted(x,ctx[:,14],pulse[key][0],params)
        extra = mix(corrected,ctx[:,2],np.expm1(ctx[:,6]))
        extras[key] = np.concatenate([extras[key],extra[None]])
    bad = abs(values[0,:,:2]-y[:,None])>1
    rows = []
    for j,key in enumerate(NAMES):
        v = values[j]
        p = v[:,:2]
        e = abs(p-y[:,None])
        d = abs(v[:,3:]-v[:,2:3])
        row = dict(id=key,**rated(p,y),light=e[y<3.4].mean(),heavy=e[y>=4.6].mean(),
                   medium=e[abs(y-4)<.6].mean(),long=e[stack['long']].mean(),
                   fixed=((e<=1)&bad).sum(),added=((e>1)&~bad).sum(),
                   old_errors=e[bad].mean(),pitch=d[:,:2].mean(),tract=d[:,3:].mean(),
                   p90=np.quantile(e,.9),people=(e>1).any(1).sum())
        for name,data in extras.items():
            w = data[j]
            if name=='teacher':
                info = teacher(w.reshape(3,2,7,2))
            elif name=='ears':
                info = controls(w.reshape(37,10))
            else:
                info = actual(w.reshape(8,4))
            row.update({name+'_'+k:item for k,item in info.items()})
        rows.append(row)
    result = pd.DataFrame(rows)
    result.to_csv(DIR/'combined.csv',index=False)
    save(DIR/'combined.npz',p=values,seconds=seconds,methods=NAMES,keep=KEEP,y=y,**extras)
    print(result[['id','mae','cost','long','gap','big','light','heavy','pitch']].round(4).to_string(index=False))


def strength(private):
    """Retain more phase information on long recordings as a sensitivity check."""
    d = read(DIR/'combined.npz')
    t = d['seconds']
    long = t>=10
    w = expit((10-np.minimum(t,20))/2)[:,None]
    records = []
    for key in [LEAD,ADJUSTED]:
        index = NAMES.index(key)
        for floor in [0.,.5,1.]:
            def change(x,weight):
                return (x[1]+(x[index]-x[1])*(1+floor*(1/weight-1))).clip(1,7)
            p = change(d['p'],w)[:,:2]
            row = dict(id=key,floor=floor,**rated(p[long],d['y'][long]))
            if private:
                s = change(d['tt'],expit(-5)).reshape(8,4)
                row.update(actual(s))
            records.append(row)
    pd.DataFrame(records).to_csv(DIR/'strength.csv',index=False)


def device_effects():
    # A diagnostic with simultaneous access to four devices, unavailable in single-mic inference.
    x = np.nanmean(read(DIR/'bias-personal.npz')['stored'][0],axis=0)
    records = []
    full = read(OLD/'local.npz')
    all_takes = full['context'][:,:3].mean(1).reshape(8,4)
    np.testing.assert_allclose(all_takes[:6],x,atol=.00005)
    for name,p in [('full',all_takes),('matched30',read(DIR/'time-tt.npz')['p'][:,:,0,0,-1]),
                   ('ten-half',read(DIR/'time-tt.npz')['p'][:,:,4,0,-1])]:
        v = p[:6]
        d = p-p.mean(1,keepdims=True)
        frac = (d[:6].mean(0)**2).mean()/(d[:6]**2).mean()
        bias = d[:6].mean(0)
        # One earlier attempt or a separate speaker supplies each device's baseline.
        for mode,offset in [('skip',np.zeros((6,4))),('prior',d[:6]),
                            ('other',np.tile(d[6:].mean(0),(6,1)))]:
            s = v[None,:,:]-offset[:,None,:]
            records.append(dict(path=name,ref=mode,share=frac,**paired(s),
                                **{f'b{i}':b for i,b in enumerate(bias)}))
        # Different offsets for every held-out take. Only comparable for the spread diagnostic.
        q = v-(d[:6].sum(0)-d[:6])/5
        records.append(dict(path=name,ref='five',share=frac,span=np.ptp(q,axis=1).mean()))
    pd.DataFrame(records).to_csv(DIR/'devices.csv',index=False)


def intervals():
    rows = []
    def compare(method,base,metric,group,new,old):
        delta = np.asarray(new-old)
        assert delta.ndim==1 and np.isfinite(delta).all()
        n = len(delta)
        ids = np.random.default_rng(49079).integers(n,size=(20000,n))
        low,high = np.quantile(delta[ids].mean(1),[.025,.975])
        rows.append(dict(id=method,base=base,metric=metric,group=group,n=n,delta=delta.mean(),
                         low=low,high=high,better=(delta<-1.e-6).sum(),worse=(delta>1.e-6).sum()))
    d = read(DIR/'combined.npz')
    y = d['y']
    err = d['p'][:,:,:2]-y[:,None]
    costs = objective(d['p'][:,:,:2],y[:,None],GRADE)
    for sel,mask in [('all',np.ones(len(y),bool)),('light',y<3.4),('heavy',y>=4.6),
                     ('medium',abs(y-4)<.6),('long',d['seconds']>=10)]:
        for i,k in enumerate(NAMES):
            for b in [0,1]:
                for field,v in [('mae',abs(err).mean(2)),('cost',costs.mean(2)),
                                ('gap',abs(err[:,:,1]-err[:,:,0]))]:
                    compare(k,NAMES[b],field,sel,v[i,mask],v[b,mask])
    t = read(DIR/'time-rated.npz')
    s = t['p'][:,:,:,0,-1]
    error = abs(s-y[d['seconds']>=10,None,None]).mean(1)
    gap = abs(s[:,0]-s[:,1])
    for i,k in enumerate(t['schemes']):
        for field,v in [('mae',error),('gap',gap)]:
            compare(k,'whole',field,'long',v[:,i],v[:,0])
    c = read(DIR/'bias-external.npz')
    def gap(z):
        return abs(z[:,:,1:]-z[:,:,:1]).mean(2)
    for mode in ['stored','wrong-channel','other-person']:
        v = gap(c[mode])
        for i,k in enumerate(c['methods']):
            compare(k,'skip','gap','ears-'+mode,v[i],v[0])
            if mode!='stored':
                compare(k,mode,'gap','ears',gap(c['stored'])[i],v[i])
    pd.DataFrame(rows).to_csv(DIR/'intervals.csv',index=False)


if __name__=='__main__':
    import sys
    private = '--private' in sys.argv
    comparisons(private)
    strength(private)
    if private:
        device_effects()
    intervals()
