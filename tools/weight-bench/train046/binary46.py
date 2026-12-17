"""Study a dedicated light-vs-rest detector. All thresholds and model choices use inner speakers."""
import time
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.svm import SVC
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from common import speech,kernel
from classical import masks,pack
from grid import ROOT,OUT,BANDS,save,population
from assess import weight_info

DIR = ROOT/'binary'


def learn(blocks,y,train):
    targets = (y<3.4).astype(int)
    weights = np.where(targets[train],len(y[train])/(2*targets[train].sum()),
                                 len(y[train])/(2*(1-targets[train]).sum()))
    result = {}
    grams = {key:kernel(x,train) for key,x in blocks.items()}
    for name,parts in [('cam',['cam']),('harmonics',['reduced']),('acoustic',['cam','aux','mel']),
                       ('joined',['cam','aux','mel','reduced']),('encoder',['early','late']),
                       ('broad',['cam','aux','mel','reduced','early','late','flat_cam'])]:
        K = sum(grams[key] for key in parts)/len(parts)
        v = K[:,train]
        z = v[train]
        u = 2*targets[train]-1.
        for alpha in [.1,1.,10.]:
            w = np.linalg.solve(z+alpha*np.diag(1/weights),np.c_[u,np.ones(len(u))])
            mu = w[:,0].sum()/w[:,1].sum()
            value = mu+v@(w[:,0]-mu*w[:,1])
            result[f'{name}_ridge_{alpha}'] = expit(2*value)
            svc = SVC(C=1/alpha,kernel='precomputed',class_weight='balanced')
            svc.fit(z,targets[train])
            result[f'{name}_svm_{alpha}'] = expit(svc.decision_function(v))
        # Fold-local weighted linear logistic model with equally scaled blocks.
        raw = []
        for key in parts:
            a = blocks[key]
            h = ((a-a[train].mean(0))/a[train].std(0).clip(.01)).clip(-5,5)
            raw.append(h/np.sqrt(h.shape[1]*len(parts)))
        x = np.concatenate(raw,axis=1)
        for c in [1.,10.]:
            model = LogisticRegression(C=c,class_weight='balanced',max_iter=400)
            result[f'{name}_logit_{c}'] = model.fit(x[train],targets[train]).predict_proba(x)[:,1]
    return result


def gather():
    f,y,_,_,_ = speech()
    blocks = {k:f[k] for k in ['aux','cam','mel','reduced','flat_cam']}
    matrix = np.load(OUT/'weight043/matrix.npz')['x'][:260,374:].astype(float)
    blocks['early'],blocks['late'] = np.split(matrix,2,axis=1)
    start = time.monotonic()
    for r in range(10):
        g = np.load(ROOT/f'fusion/{r}.npz')['group']
        dest = DIR/f'{r}.npz'
        if not dest.exists():
            scores = [learn(blocks,1+6*y.repeat(2),t) for t in masks(g)]
            save(dest,**{k:pack([s[k] for s in scores],g) for k in scores[0]})
        print(r+1,round(time.monotonic()-start,1),flush=True)


def choose(scores,ref):
    # Compare allowing the detector to move a middle result into light against
    # a simpler rule that only changes the lower boundary. Include no change.
    cut = np.arange(.25,.91,.05)
    caps = np.array([3.65,3.9,4.2,4.6])
    layers = np.concatenate([scores,np.mean(scores,axis=0,keepdims=True)])
    values = layers[:,None,None,:]>=cut[None,:,None,None]
    flags = (values&(ref<caps[:,None])).reshape(-1,len(ref))
    baseline = ref[None]<np.array([3.4,3.5,3.6,3.7,3.8,3.9])[:,None]
    return np.vstack([baseline,flags|(ref<3.4)])


def select(p,base,label,cost):
    new = p&~(base<3.4)
    benefit = new[:,label==0].sum(1)
    harm = new[:,label==1].sum(1)+4*new[:,label==2].sum(1)
    # Count microphone switches on both sides and penalize extra flips.
    utility = cost*benefit-harm-.25*(p[:,::2]!=p[:,1::2]).sum(1)
    return utility.argmax()


def run():
    y = population('weight').weight.to_numpy()
    truth = np.digitize(y,BANDS)
    label = truth.repeat(2)
    decisions = {}
    raw = {}
    for rep in range(10):
        with np.load(DIR/f'{rep}.npz') as models:
            x = np.stack([models[name] for name in models.files])
            for name,a in zip(models.files,x):
                raw.setdefault(name,np.zeros(260))[:] += a[0]*.1
        with np.load(ROOT/f'fusion/{rep}.npz') as data:
            z,g = data['044'],data['group']
        for k in range(5):
            tr,te = g!=k,g==k
            assert np.isnan(x[:,k+1,te]).all() and np.isfinite(x[:,k+1,tr]).all()
            fit = choose(x[:,k+1,tr],z[k+1,tr])
            test = choose(x[:,0,te],z[0,te])
            for name,limit in [('boundary',6),('detector',len(fit))]:
                for cost in [1,1.5,2,3]:
                    row = select(fit[:limit],z[k+1,tr],label[tr],cost)
                    key = f'{name}_{cost}'
                    decisions.setdefault(key,np.zeros(260))[te] += test[row]*.1
    auc = []
    for key,v in raw.items():
        auc.append(dict(model=key,original=roc_auc_score(truth==0,v[::2]),medium=roc_auc_score(truth==0,v[1::2])))
    pd.DataFrame(auc).to_csv(ROOT/'binary-auc.csv',index=False)
    long,rare = weight_info()
    prior = np.load(ROOT/'channel-scores.npz')['prior'][:,:2]
    base = np.digitize(prior,BANDS)
    rows = []
    for name in ['prior',*decisions]:
        pred = base.copy()
        if name!='prior':
            extra = decisions[name].reshape(-1,2)>.5
            pred[extra&(base==1)] = 0
        for j in range(2):
            ok = pred[:,j]==truth
            rows.append(dict(method=name,mic=j,correct=ok.sum(),light=ok[truth==0].sum(),
                             false_light=((pred[:,j]==0)&(truth!=0)).sum(),opposite=(abs(pred[:,j]-truth)==2).sum(),
                             long=ok[long].sum(),rare=ok[rare].sum(),flips=(pred[:,0]!=pred[:,1]).sum()))
    df = pd.DataFrame(rows)
    df.to_csv(ROOT/'binary.csv',index=False)
    print(df.to_string(index=False))


if __name__=='__main__':
    gather()
    run()
