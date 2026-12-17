"""What do independently trained EGG predictors add on actual listener-rated speech?"""
import numpy as np
import pandas as pd
from common import speech,kernel,ridge,weights,partitions
from assess import metrics
from grid import ROOT,save,population
from transfer import summarize


def frozen_predictions():
    rows = pd.read_csv(ROOT/'contactnet-rows.csv')
    avid = pd.read_csv(ROOT/'avid-coverage.csv')
    libri = rows.corpus.eq('libri')
    assert np.array_equal(rows.loc[libri,'key'],population('weight').key.values.repeat(2))
    assert not rows.loc[libri,'development'].any()
    assert rows[rows.corpus=='avid'].person.nunique()==50
    assert rows[rows.corpus=='ptdb'].person.nunique()==20
    assert rows[rows.development].person.nunique()==42
    te = rows.corpus.eq('avid') & ~rows.development
    external = avid[avid.who>30].reset_index(drop=True)
    assert np.array_equal(rows.loc[te,'key'].values,external.key.values.repeat(2))
    with np.load(ROOT/'contactnet.npz') as data:
        assert len(data.files)==24
        views = {k:data[k][libri] for k in data.files}
        reports = [summarize(external,{k:data[k][te,j] for k in data.files},label,'heldout')
                   for j,label in enumerate(['c35','c50'])]
    table = pd.concat(reports,ignore_index=True)
    table.to_csv(ROOT/'contactnet-pairs.csv',index=False)
    print(table.query("label=='c35' and model.str.startswith('both')").round(3).to_string(index=False))
    return views


def speech_check(views):
    f,y,_,long,group = speech()
    actual = 1+6*y
    inputs = {}
    for source in ['ptdb','avid','both']:
        for block,models in [('pitch',['pitch']),('shape',['shape','filtered','paired_no_pitch']),
                             ('dual',['wave_shape','paired']),('all',['shape','tabular','wave','filtered',
                                                                     'wave_shape','paired','paired_no_pitch'])]:
            inputs[source+'_'+block] = np.hstack([views[source+'-'+k] for k in models])
    inputs['all_sources'] = np.hstack([v for k,v in inputs.items() if k.endswith('_all')])
    methods = {}
    for rep,k,tr,te in partitions(group):
        acoustic = sum(kernel(f[key],tr) for key in ['aux','mel','cam'])/3
        with np.load(ROOT/f'fusion/{rep}.npz') as raw:
            assert np.array_equal(raw['group'][te],np.full(len(te),k))
            harmonics = raw['harmonics'][0,te]
            ref = raw['044'][0,te]
        w = weights(y[tr//2],long[tr//2])
        def score(mat):
            return ridge(mat,tr,te,actual[tr//2],w)[:,0]
        np.testing.assert_allclose(.5*(score(acoustic)+harmonics),ref,atol=.00005)
        def record(name,value):
            methods.setdefault(name,np.zeros(260))[te] += value/10
        record('044_cpu',ref)
        for key,z in inputs.items():
            C = kernel(z,tr)
            record(key+'_only',score(C))
            for pct in [5,20,50]:
                aug = (1-pct/100)*acoustic+(pct/100)*C
                record(key+'_'+str(pct),.5*(score(aug)+harmonics))
    summary = metrics(np.stack(list(methods.values())).reshape(-1,len(y),2),actual,'weight')
    summary.insert(0,'method',list(methods))
    summary.to_csv(ROOT/'contactnet-weight.csv',index=False)
    save(ROOT/'contactnet-weight.npz',**methods)
    print(summary.query("method.str.startswith(('044','all_sources','both_'))")[
          ['method','o_correct','s_correct','o_rare','s_rare','o_mae','s_mae',
           'o_light','s_light','o_false_light','s_false_light']].round(3).to_string(index=False))


if __name__=='__main__':
    speech_check(frozen_predictions())
