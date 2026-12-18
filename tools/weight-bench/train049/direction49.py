"""Fit small continuous corrections with the same directional loss as the main study."""
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from combined49 import DIR,OLD,KEEP,PATH,read,save,mix,terms,model,IX,inputs,R,K
from panel47 import objective
from time49 import rated
from assess48 import actual,controls,teacher

VIEWS = ['score','phase','adjusted']
NAMES = ['duration']+[f'{v}-{k}' for v in VIEWS for k in [1,2,3,5]]


def design(x,f0,p,params,view):
    if view=='score':
        return (p-4)[...,None]
    if view=='adjusted':
        x = x-terms(f0,params['pitch_mu'],params['pitch_sd'])@params['trend']
    return ((x[...,params['ids']]-params['mu'])/params['sd']).clip(-4,4)


def fit(x,f0,base,seconds,y):
    # Fit to both native and virtual channels, using only the two inner held-out scores.
    mean = base.mean(-1)
    target = y[:,None]-mean
    fit_adj = model(x,f0,target)
    phase = x[:,:2,30:66].reshape(-1,36)
    fit_raw = dict(mu=phase.mean(0),sd=phase.std(0).clip(1.e-6),ids=np.arange(30,66))
    v = mix(mean,base[:,:,2],seconds[:,None])
    influence = expit((10-np.minimum(seconds,20))/2)[:,None]
    for view,params in zip(VIEWS,[{},fit_raw,fit_adj]):
        h = design(x,f0,mean,params,view)
        # Edit consistency is defined on correction differences. The score-only control has no edits.
        shift = h[:,1]-h[:,0]
        if view!='score':
            shift = np.vstack([shift,(h[:,3:]-h[:,2:3]).reshape(-1,h.shape[2])])
        d = h[:,:2].reshape(-1,h.shape[2])
        regular = np.eye(d.shape[1])*.5*d.shape[1]+.25*shift.T@shift
        for k in (1,2,3,5):
            def loss(coef):
                b = coef[1:]
                delta = (d@b+coef[0]).reshape(-1,2)
                update = .30*np.tanh(delta/.30)
                cost,g = objective(v+influence*update,y[:,None],(k,k,0),grad=True)
                gradient = (g*influence*(1-(update/.30)**2)).ravel()
                reg = regular@b
                return cost.sum()+b@reg,np.r_[gradient.sum(),d.T@gradient+2*reg]
            opt = minimize(loss,np.zeros(d.shape[1]+1),jac=True,method='L-BFGS-B',options={'maxiter':300})
            if not opt.success:
                raise RuntimeError(opt.message)
            yield view,params,opt.x


def predict(x,f0,p,seconds,models):
    q = p.mean(-1)
    even = p[...,2]
    items = [mix(q,even,seconds)]
    for view,params,coef in models:
        a = design(x,f0,q,params,view)
        change = .30*np.tanh((a@coef[1:]+coef[0])/.30)
        items.append(mix((q+change).clip(1,7),even,seconds))
    return np.stack(items)


def test(private=False):
    a = read(OLD/'stack.npz')
    raw = inputs()
    y,seconds = a['y'],raw['seconds'][KEEP]
    x = np.concatenate([read(DIR/f'{part}/rated.npz')['x'] for part in ['pulse','edits']],axis=1)
    f0 = raw['a'][IX[KEEP][:,PATH],0]
    scores = np.full((len(NAMES),R,len(KEEP),len(PATH)),np.nan)
    for r in range(R):
        for k in range(K):
            test = a['blocks'][r]==k
            tr = ~test
            models = fit(x[tr],f0[tr],a['inner'][r,k,tr].astype(float),seconds[tr],y[tr])
            pred = a['outer'][r,test][:,PATH].astype(float)
            scores[:,r,test] = predict(x[test],f0[test],pred,seconds[test,None],models)
    assert np.isfinite(scores).all()
    values = scores.mean(1)
    bench = read(DIR/'combined.npz')
    np.testing.assert_allclose(values[0],bench['p'][1],atol=2.e-6)
    models = list(fit(x,f0,a['outer'][:,:,:2].mean(0,dtype=float),seconds,y))
    extras = {}
    files = {'teacher':'external','ears':'ears'}
    if private:
        files['tt'] = 'matched'
    for name,file in files.items():
        ctx = read(OLD/f'{file}.npz')['context']
        if name=='teacher':
            ctx = ctx[-84:]
        if name=='tt':
            ctx = ctx.reshape(8,5,4,25)[:,1].reshape(-1,25)
        z = read(DIR/f'pulse/{name}.npz')['x'].reshape(-1,86)
        extras[name] = predict(z,ctx[:,14],ctx[:,:3],np.expm1(ctx[:,6]),models)
    records = []
    for key,v in zip(NAMES,values):
        j = NAMES.index(key)
        p = v[:,:2]
        e = p-y[:,None]
        lo,hi = y<3.4,y>=4.6
        d = abs(v[:,3:]-v[:,2:3])
        row = dict(id=key,**rated(p,y),light=abs(e[lo]).mean(),heavy=abs(e[hi]).mean(),
                   medium=abs(e[~(lo|hi)]).mean(),long=abs(e[a['long']]).mean(),
                   light_in=(e[lo]>.125).sum(),light_out=(e[lo]<-.125).sum(),
                   heavy_in=(e[hi]<-.125).sum(),heavy_out=(e[hi]>.125).sum(),
                   pitch=d[:,:2].mean(),tract=d[:,3:].mean())
        for name,data in extras.items():
            w = data[j]
            if name=='teacher':
                info = teacher(w.reshape(3,2,7,2))
            elif name=='ears':
                info = controls(w.reshape(37,10))
            else:
                info = actual(w.reshape(8,4))
            row.update({name+'_'+k:item for k,item in info.items()})
        records.append(row)
    result = pd.DataFrame(records)
    result.to_csv(DIR/'direction.csv',index=False)
    save(DIR/'direction.npz',p=values,methods=NAMES,keep=KEEP,**extras)
    print(result[['id','mae','cost','light','medium','heavy','big','light_in','heavy_in']].round(4).to_string(index=False))


if __name__=='__main__':
    import sys
    test('--private' in sys.argv)
