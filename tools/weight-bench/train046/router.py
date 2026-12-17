"""Cross-fit a gate between ordinary speech and explicitly pitch/size-opposed experts."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.linear_model import LogisticRegression,Ridge
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from common import speech,kernel,weights
from grid import ROOT,PRIOR,BANDS,inputs,save
from assess import metrics
from classical import masks,pack
from opposed import indicators,laplacian,predict

VIEWS = ['contrast','acoustic']
FAMILIES = ['regular','either','both','matched','all']


def experts(f,y,long,P,S,group):
    columns = []
    for m in masks(group):
        tr = np.flatnonzero(m)
        te = np.flatnonzero(~m)
        k = {key:kernel(f[key],tr) for key in ['aux','cam','mel','detail','own','shift']}
        base = (k['aux']+k['cam']+k['mel'])/3
        views = dict(acoustic=base,contrast=.3*base+.35*k['detail']+.2*k['own']+.15*k['shift'])
        ids = tr[::2]//2
        a,b = np.array(list(combinations(range(len(ids)),2))).T
        conflict = indicators(y[ids],P[2*ids],S[2*ids],a,b)
        w = weights((y[tr//2]-1)/6,long[tr//2])
        matrix = np.diag(w+2.)
        matrix[np.arange(len(tr)),np.arange(len(tr))^1] = -2.
        row = {}
        for tag in FAMILIES:
            loss = matrix if tag=='regular' else matrix+4*laplacian(len(ids),a,b,conflict[tag])
            for name in VIEWS:
                r = np.zeros(len(group))
                r[te] = predict(views[name],loss,y.repeat(2),tr,te)
                row[name+'_'+tag] = r
        columns.append(row)
    return {k:pack([v[k] for v in columns],group) for k in columns[0]}


def routing(table,group,y,pitch,size):
    methods = {}
    conf = {}
    def store(name,te,p):
        methods.setdefault(name,np.zeros(len(group)))[te] = p
    for fold in range(5):
        tr,te = group!=fold,group==fold
        # The stacked model never receives labels, speaker ID or alternate mics as inputs.
        values = {k:np.where(te,v[0],v[fold+1]) for k,v in table.items()}
        prior = values['044']
        robust = values['contrast_either']
        delta = robust-prior
        predictions = np.stack(list(values.values())).T
        z = np.c_[prior,robust,pitch,size,prior-4,abs(prior-4),abs(delta),predictions.std(1),
                  (pitch*np.sign(delta)),size*np.sign(delta),np.abs(prior-3.4),np.abs(prior-4.6)]
        def logistic(train,test,labels):
            model = make_pipeline(StandardScaler(),LogisticRegression(C=.018,max_iter=400))
            return model.fit(train,labels).predict_proba(test)
        def reg(train,test,labels):
            model = make_pipeline(StandardScaler(),Ridge(alpha=150))
            return model.fit(train,labels).predict(test)
        cost = lambda score: abs(y-score)+.5*abs(np.digitize(y,BANDS)-np.digitize(score,BANDS))
        decision = cost(robust)<cost(prior)
        gate = logistic(z[tr],z[te],decision[tr])[:,1]
        store('probability_gate',te,prior[te]+gate*delta[te])
        store('hard_gate',te,np.where(gate>=.5,robust[te],prior[te]))
        store('flat_mix',te,prior[te]+.4*delta[te])
        # Fit a fractional correction by squared error, so the training
        # features are multiplied by the disagreement but the test gate is not.
        scale = StandardScaler().fit(z[tr])
        design = np.c_[np.ones(len(z)),scale.transform(z)]
        learner = Ridge(alpha=12,fit_intercept=False).fit(
            design[tr]*delta[tr,None],(y-prior)[tr])
        fraction = learner.predict(design[te]).clip(0,1)
        store('gate_delta',te,prior[te]+delta[te]*fraction)
        store('regression',te,prior[te]+reg(z[tr],z[te],(y-prior)[tr]))
        store('stack',te,prior[te]+reg(predictions[tr],predictions[te],(y-prior)[tr]))
        # Learn whether a disagreement should alter the broad range, separately from
        # predicting the magnitude. Preserve the old reading when evidence is weak.
        labels = np.digitize(y,BANDS)
        p = logistic(z[tr],z[te],labels[tr])
        base = np.digitize(prior[te],BANDS)
        evidence = p[np.arange(te.sum()),base]
        order = np.argmax(p,1)
        for threshold in [.1,.25]:
            prefer = p.max(1)-evidence>threshold
            revised = np.clip(prior[te],np.array([1.,3.4,4.6])[order],np.array([3.3999,4.5999,7])[order])
            store(f'zone_{threshold}',te,np.where(prefer,revised,prior[te]))
        hit = np.digitize(prior,BANDS)==labels
        confidence = logistic(z[tr],z[te],hit[tr])[:,1]
        for name,c in [('gate',gate),('probability',evidence),('confidence',confidence)]:
            conf.setdefault(name,np.zeros(len(group)))[te] = c
        for key in ['044','contrast_either','contrast_regular','acoustic_either','acoustic_all']:
            store(key,te,values[key][te])
    return methods,conf


def main():
    f,y,_,long,g = speech()
    y = 1+6*y
    x,_ = inputs('weight')
    for key,i in [('own',1),('shift',2)]:
        f[key] = x[:,:,[i*72+62,i*72+69]].reshape(260,-1).astype(float)
    ref = []
    for i in range(len(y)):
        with np.load(PRIOR/f'libri/{i}.npz') as raw:
            ref.append(np.stack([raw['pitch'][:,0],raw['dsp'][:,1]]))
    p,s = np.array(ref).transpose(1,0,2).reshape(2,-1)
    a,b = np.array(list(combinations(range(len(y)),2))).T
    seen = np.zeros(len(a))
    curves,pairs,confs = {},{},{}
    for r in range(10):
        with np.load(ROOT/f'fusion/{r}.npz') as z:
            group = z['group']
            prev = z['044']
        path = ROOT/'gates'/f'{r}.npz'
        if not path.exists():
            save(path,**experts(f,y,long,p,s,group))
        with np.load(path) as raw:
            table = {k:raw[k] for k in raw.files}
        table['044'] = prev
        methods,conf = routing(table,group,y.repeat(2),p,s)
        together = group[::2][a]==group[::2][b]
        seen += together
        for key,v in methods.items():
            value = v.reshape(-1,2)
            curves.setdefault(key,np.zeros_like(value))[:] += value/10.
            pairs.setdefault(key,np.zeros((len(a),2)))[together] += (value[a]-value[b])[together]
        for key,v in conf.items():
            confs.setdefault(key,np.zeros((130,2)))[:] += v.reshape(-1,2)/10.
        print('partition',r,flush=True)
    table = metrics(np.stack(list(curves.values())),y,'weight')
    table.insert(0,'method',list(curves))
    right = np.stack(list(pairs.values()))*(y[a]-y[b])[:,None]>0
    for name,use in indicators(y,p[::2],s[::2],a,b).items():
        ok = use&(seen>0)
        table['o_pair_'+name],table['s_pair_'+name] = right[:,ok].sum(1).T
    for key,u in confs.items():
        hit = np.digitize(curves['044'],BANDS)==np.digitize(y,BANDS)[:,None]
        print(key,[round(roc_auc_score(hit[:,i],u[:,i]),3) for i in range(2)])
    table.to_csv(ROOT/'router.csv',index=False)
    save(ROOT/'router.npz',**curves,**confs)
    print(table[['method','o_correct','s_correct','o_rare','s_rare','o_light','s_light',
                 'o_pair_both','s_pair_both','o_pair_all','s_pair_all','o_mae','s_mae']].round(3).to_string(index=False))


if __name__=='__main__':
    main()
