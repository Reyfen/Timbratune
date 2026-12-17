"""Train only on synthetic responses. Test transfer to 260 unseen measured spaces."""
import numpy as np
import pandas as pd
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from channels import NAMES
from rooms import DIR,EXTRA
from grid import ROOT,save,population
from channel_fit import get_inputs,compare,evaluate
from uncertainty import grouped_improvement

ARMS = {'prior':[0,1],'band':[0,7],'room':[0,8],'mixed':[0,1,0,7,0,8]}


def inputs():
    data,y,long = get_inputs()
    extra = []
    for r in population('weight').itertuples():
        with np.load(DIR/f'{r.i}.npz') as raw:
            assert raw['key']==r.key and list(raw['conditions'])==EXTRA
            extra.append({k:raw[k] for k in data})
    return {k:np.concatenate([v,np.stack([a[k] for a in extra])],axis=1) for k,v in data.items()},y,long


def routing(data,include_measured=False,folder=DIR,paths_out=None,output=None,diagnose=False):
    # Channel labels are only used to train the detector on training speakers.
    # Combine the experts within each fold before averaging across repetitions.
    z = np.concatenate([data['x'],data['reduced']],axis=2)
    methods = {}
    probs = []
    paths = [0,1,4,5,6,7,8]
    classes = [0,0,0,0,0,1,2]
    arms = ['prior','band','room']
    if include_measured:
        paths += [10,11]
        classes += [3,3]
        arms.append('measured')
    for rep in range(10):
        group = np.load(ROOT/f'fusion/{rep}.npz')['group'][::2]
        p = np.zeros((*z.shape[:2],len(arms)))
        for k in range(5):
            train = z[group!=k][:,paths]
            label = np.tile(classes,len(train))
            detector = make_pipeline(StandardScaler(),LogisticRegression(C=.025,max_iter=400,class_weight='balanced'))
            detector.fit(train.reshape(-1,z.shape[-1]),label)
            p[group==k] = detector.predict_proba(z[group==k].reshape(-1,z.shape[-1])).reshape(-1,z.shape[1],len(arms))
        scores,acoustic = [],[]
        for arm in arms:
            with np.load(folder/f'{arm}-{rep}.npz') as v:
                scores.append(.5*(v['acoustic']+v['harmonics']))
                acoustic.append(v['acoustic'])
        scores = np.stack(scores,2)
        for label,w in [('soft',p),('hard',np.eye(len(arms))[p.argmax(2)])]:
            methods.setdefault(label,np.zeros(z.shape[:2]))[:] += (w*scores).sum(2)*.1
        if diagnose:
            # Keep the same detector, speaker splits and routing. Change only
            # how much the harmonic branch contributes in difficult conditions.
            rows,cols = np.indices(p.shape[:2])
            index = p.argmax(2)
            a = np.stack(acoustic,2)[rows,cols,index]
            b = scores[rows,cols,index]
            for name,mix in [('acoustic_only',a),('half_harmonic',np.where(index==0,b,(a+b)*.5)),
                             ('guarded',np.where(index==0,b,a))]:
                methods.setdefault(name,np.zeros(z.shape[:2]))[:] += mix*.1
        probs.append(p)
    report = pd.DataFrame(np.mean(probs,(0,1)),columns=['generic',*arms[1:]])
    report.insert(0,'condition',paths_out or NAMES+EXTRA)
    report.to_csv(ROOT/(output or ('measured-detector.csv' if include_measured else 'room-detector.csv')),index=False)
    return methods


def interval(scores,y,methods=None,output="room-intervals.csv"):
    # Both rooms for a reader stay together. The same 130 people supply all conditions.
    rows = []
    label = np.digitize(y,[.4,.6])
    reader = np.repeat(np.arange(len(y)),2)
    use = np.ones(len(reader),bool)
    def hits(z):
        return (np.digitize(z[:,10:12],[3.4,4.6])==label[:,None]).ravel()
    for name in methods or ['band','room','mixed','soft','hard']:
        stats = grouped_improvement(reader,use,hits(scores[name]),hits(scores['prior']))
        rows.append(dict(method=name,**stats))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/output,index=False)
    print(result.round(3).to_string(index=False))


if __name__=='__main__':
    torch.set_num_threads(1)
    data,y,long = inputs()
    scores = compare(data,y,long,NAMES+EXTRA,ARMS,DIR)
    np.testing.assert_allclose(scores['prior'][:,:10],np.load(ROOT/'channel-scores.npz')['prior'],atol=.00005)
    scores.update(routing(data))
    save(ROOT/'room-scores.npz',**scores)
    evaluate(scores,1+6*y,NAMES+EXTRA,'rooms.csv')
    interval(scores,y)
