"""Cross-fit the range probabilities for 0.4.6 by speaker. All room variants stay together."""
import time
import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import roc_auc_score
from networks import fit
from common import weights,ridge
from frozen46 import gram
from grid import ROOT,BANDS,save,population
from classical import masks,SPLITS
from unseen_rooms import assemble,MODELS
from assess import weight_info

DIR = ROOT/'certainty'
DEV = [0,1,7,8,10,11]
DESIGNS = ['scalar','separate','context']
CONDITIONS = {'original':[0],'medium':[1],'narrow':[13],'rooms':[10,11],'reserved':list(range(15,25))}


def logistic(C):
    return make_pipeline(StandardScaler(),LogisticRegression(C=C,max_iter=400))


def features(data,y,long,group):
    # For inner predictions only score the six development paths.
    # An outer prediction additionally covers every channel intervention.
    count = data['x'].shape[1]
    result = np.full((6,len(y),count,7),np.nan)
    train = masks(group)
    z = np.concatenate([data['x'],data['reduced']],2)
    arms = []
    for cols in MODELS.values():
        u = data['reduced'][:,cols].reshape(-1,36)
        h = data['reduced'].reshape(-1,36)
        _,scores = fit(u,y.repeat(2),long.repeat(2),train.repeat(2,axis=1),'cpu',extra=h)
        arms.append(1+6*scores.reshape(len(train),len(y),count))
    for j,(tr,held) in enumerate(zip(train,SPLITS)):
        te = np.flatnonzero(~tr)
        assert not np.isin(group[tr],held).any()
        paths = np.arange(count) if len(held)==1 else DEV
        index = np.ix_(te,paths)
        route = z[tr][:,[0,1,4,5,6,7,8,10,11]].reshape(-1,410)
        labels = np.tile([0,0,0,0,0,1,2,3,3],tr.sum())
        classifier = make_pipeline(StandardScaler(),
            LogisticRegression(C=.025,max_iter=400,class_weight='balanced'))
        p = classifier.fit(route,labels).predict_proba(z[index].reshape(-1,410))
        one = np.arange(len(p)),p.argmax(1)
        w = weights(y[tr].repeat(2),long[tr].repeat(2))
        a,b = [],[]
        for cols,v in zip(MODELS.values(),arms):
            u = data['x'][tr][:,cols].reshape(-1,374)
            mu,sd = u.mean(0),u.std(0).clip(.01)
            X = ((u-mu)/sd).clip(-5,5)
            T = ((data['x'][index].reshape(-1,374)-mu)/sd).clip(-5,5)
            # ridge reads train/train and test/train only.
            K = np.vstack([gram(X,X),gram(T,X)])
            s = ridge(K,np.arange(len(u)),np.arange(len(u),len(K)),y[tr].repeat(2),w)
            a.append(1+6*s.ravel())
            b.append(v[j][index].ravel())
        a,b = np.stack(a,1),np.stack(b,1)
        m,n = a[one],b[one]
        values = np.c_[.5*(m+n),m,n,abs(m-n),((a+b)*.5).std(1),p[one],p[:,0]]
        values = values.reshape(len(te),len(paths),-1)
        for k in held:
            use = group[te]==k
            r = 0 if len(held)==1 else 1+sum(held)-k
            result[r][np.ix_(te[use],paths)] = values[use]
    assert np.isfinite(result[0]).all()
    for k in range(5):
        assert np.isnan(result[k+1,group==k]).all()
        assert np.isfinite(result[k+1,group!=k][:,DEV]).all()
    return result


def estimate(z,group,truth):
    # Calibrate with the same total weight for each speaker irrespective of path count.
    output = {}
    for k in range(5):
        tr,te = group!=k,group==k
        val = z[1+k,tr][:,DEV].reshape(-1,7)
        test = z[0,te].reshape(-1,7)
        target = truth[tr].repeat(len(DEV))
        for name,ids in zip(DESIGNS,[[0],[1,2],[1,2,3,4,5,6]]):
            model = logistic(.7/len(DEV))
            model.fit(val[:,ids],target)
            p = model.predict_proba(test[:,ids])
            assert p.shape[1]==3
            output.setdefault(name,np.zeros((*z.shape[1:3],3)))[te] = p.reshape(te.sum(),-1,3)
        accuracy = np.mean(np.digitize(val[:,0],BANDS)==target)
        output.setdefault('constant',np.zeros(z.shape[1:3]))[te] = accuracy
    return output


def run():
    data,y,long = assemble()
    torch.set_num_threads(1)
    truth = np.digitize(1+6*y,BANDS)
    t = time.monotonic()
    merged = {}
    for rep in range(10):
        group = np.load(ROOT/f'fusion/{rep}.npz')['group'][::2]
        path = DIR/f'{rep}.npz'
        if not path.exists():
            save(path,values=features(data,y,long,group),group=group)
        with np.load(path) as raw:
            assert np.array_equal(group,raw['group'])
            z = raw['values']
        p = estimate(z,group,truth)
        for name,v in dict(score=z[0,:,:,0],**p).items():
            merged.setdefault(name,np.zeros_like(v))[:] += v*.1
        print(rep+1,round(time.monotonic()-t,1),flush=True)
    with np.load(ROOT/'unseen-scores.npz') as ref:
        np.testing.assert_allclose(merged['score'],ref['hard'],atol=.00005)
    save(ROOT/'certainty.npz',**merged)


def group_interval(pick,right,paths):
    # Resample speakers together with every repeated observation. For the ten
    # shared responses, independently resample environments too. For the two
    # per-speaker responses there is no shared environment to resample.
    u = pick.reshape(-1,paths)
    v = (pick&right).reshape(-1,paths)
    rng = np.random.default_rng(46122)
    a = rng.multinomial(len(u),np.full(len(u),1/len(u)),5000).astype(float)
    b = rng.multinomial(paths,np.full(paths,1/paths),5000) if paths==10 else np.ones((5000,paths))
    den = ((a@u)*b).sum(1)
    num = ((a@v)*b).sum(1)
    good = den>0
    return (u.any(1).sum(),*np.quantile(num[good]/den[good],[.025,.975]))


def report():
    y = population('weight').weight.to_numpy()
    truth = np.digitize(y,BANDS)[:,None]
    long,rare = weight_info()
    with np.load(ROOT/'certainty.npz') as raw:
        score = raw['score']
        pred = np.digitize(score,BANDS)
        hit = pred==truth
        p = {name:np.take_along_axis(raw[name],pred[:,:,None],axis=2)[:,:,0] for name in DESIGNS}
        p['constant'] = raw['constant']
        decisions = {'hard':pred}
        for name in DESIGNS:
            decisions[name] = raw[name].argmax(2)
            # Penalize confusing the two extreme labels more than an adjacent miss.
            cost = np.array([[0,1.5,6],[1,0,1],[6,1,0]])
            decisions[name+'_loss'] = (raw[name]@cost).argmin(2)
    rows,bins,choices = [],[],[]
    for condition,cols in CONDITIONS.items():
        right = hit[:,cols].ravel()
        error = abs(score[:,cols]-y[:,None]).ravel()
        for name,prob in p.items():
            a = prob[:,cols].ravel()
            ids = np.digitize(a,[.5,.6,.7,.8,.9])
            calibration = 0.
            for i,b in enumerate(['under 50','50–59','60–69','70–79','80–89','90+']):
                pick = ids==i
                if not pick.any():
                    continue
                calibration += pick.mean()*abs(a[pick].mean()-right[pick].mean())
                people,lo,hi = group_interval(pick,right,len(cols))
                bins.append(dict(condition=condition,method=name,band=b,n=pick.sum(),people=people,lo=lo,hi=hi,mean=a[pick].mean(),
                                 correct=right[pick].sum(),hit=right[pick].mean(),mae=error[pick].mean(),
                                 big=(error[pick]>1).sum(),p90=np.quantile(error[pick],.9)))
            rows.append(dict(condition=condition,method=name,n=len(a),observed=right.mean(),mean=a.mean(),
                             brier=np.mean((a-right)**2),ece=calibration,auc=roc_auc_score(right,a)))
        for name,v in decisions.items():
            m = v[:,cols]
            ok = m==truth
            choices.append(dict(condition=condition,method=name,n=m.size,correct=ok.sum(),long=ok[long].sum(),
                    rare=ok[rare].sum(),light=ok[truth.ravel()==0].sum(),false_light=((m==0)&(truth!=0)).sum(),
                    reversed=(abs(m-truth)==2).sum()))
    for name,x in [('metrics',rows),('groups',bins),('decisions',choices)]:
        df = pd.DataFrame(x)
        df.to_csv(ROOT/f'certainty-{name}.csv',index=False)
        if name=='groups':
            df = df[df.method=='separate']
        print(df.round(3).to_string(index=False))


if __name__=='__main__':
    run()
    report()
