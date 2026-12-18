"""Check the curves, selection, training masks and standalone report without a browser."""
import json
import re
import shutil
import subprocess
import numpy as np
import pandas as pd
import torch
from panel47 import (OUT, KEEP, REMOVED, LEVELS, SEPARATE, SETTINGS, ALL, FOLDS,
                     plan, split, factors, objective, inputs, IX, jobs)
from evaluate47 import GRADE, BLOCK, read_models, recipes, title, references
from net47 import terms
from results47 import read, NEW, OLD, EVEN
from sweep47 import PANEL, DEEP


def curves():
    for key in SEPARATE:
        p = np.linspace(1.,7.,1001)[:,None]
        y = np.array([1.,2.,3.,3.39,3.4,3.99,4.,4.01,4.6,5.,6.,7.])[None,:]
        v,d = objective(p,y,key,True)
        a = torch.tensor(p+np.zeros_like(y),requires_grad=True)
        loss = terms(a,torch.tensor(y),torch.tensor(factors(y,key)))
        loss.sum().backward()
        np.testing.assert_allclose(v,loss.detach().numpy(),atol=1.e-10)
        np.testing.assert_allclose(d,a.grad.numpy(),atol=1.e-10)
        np.testing.assert_allclose((objective(p+1.e-6,y,key)-objective(p-1.e-6,y,key))/2.e-6,d,atol=.00001)
        assert np.all(v[abs(p-y)<=.125]==0)
        for t,sign,ratio in [(3,1,key[0]),(5,-1,key[1]),(4,-1,1)]:
            np.testing.assert_allclose(objective(t+sign*.5,t,key)/objective(t-sign*.5,t,key),ratio)
    assert len(PANEL)==80 and len(DEEP)==8
    print('Both losses and gradients agree, including inward ratios, tolerance and the neutral midpoint.')


def training():
    base = inputs(True)
    assert np.isnan(base['y'][REMOVED]).all() and np.isnan(base['seconds'][REMOVED]).all()
    g = plan()
    assert np.all(g[:,REMOVED]==-1)
    with np.load(FOLDS) as raw:
        masks,routes = raw['train'],raw['routes']
        np.testing.assert_array_equal(raw['blocks'],g)
        assert masks.shape==(151,130) and not masks[:,REMOVED].any()
        for i,(_,_,_,tr,te) in enumerate(split(g)):
            assert np.array_equal(np.flatnonzero(masks[i]),tr)
            np.testing.assert_array_equal(np.flatnonzero(routes[i]>=0),np.sort(te))
            assert not np.isin(ALL[tr],te).any()
    for n,r,k,l,arm,tr,rows,te in jobs(base):
        assert np.isin(rows,IX[tr]).all() and not np.isin(rows,ALL[REMOVED]).any()
        assert np.array_equal(np.unique(rows//IX.shape[1]),tr)
        if r>=0:
            assert not np.isin(te,ALL[REMOVED]).any()
    data = read_models()
    assert len(data)==480
    print('Verified 151 training masks, router partitions, 480 fits per model arm and all inner masks.')
    return data


def decisions(data):
    df,p,rep,external,y,long = read()
    assert np.array_equal(y,references()[0])
    assert len(df)==1127 and df.index.is_unique and set(p)==set(df.index)
    for name in p:
        assert p[name].shape==(125,52) and np.isfinite(p[name]).all()
        np.testing.assert_allclose(rep[name].mean(0,dtype=float),p[name][:,:2],atol=1.e-7)
        val = objective(p[name][:,:2],y[:,None],GRADE)
        np.testing.assert_allclose(val.mean(),df.loc[name,'cost'])
        assert external[name].shape==(344,) and np.isfinite(external[name]).all()
    # Check every reported nested choice using just its inner validation speakers.
    choices = pd.read_csv(OUT/'choices.csv')
    assert len(choices)==950
    catalog = {title(key):q for key,q in recipes(data)}
    for row in choices.itertuples():
        r,k = row.repeat,row.fold
        picked = catalog[row.picked]
        mask = BLOCK[r]==k
        assert np.isnan(picked.inner[r,k,mask]).all()
        cost = objective(picked.inner[r,k,~mask],y[~mask,None],GRADE).mean()
        np.testing.assert_allclose(cost,row.inner_score)
        np.testing.assert_allclose(rep[row.id][r,mask],picked.outer[r,mask,:2])
    picks = pd.read_csv(OUT/'cross-picks.csv')
    assert len(picks)==6750
    groups = picks.groupby(['id','repeat','fold'])
    counts = groups.size()
    assert len(counts)==1500
    assert (groups.net.nunique()==counts).all() and (groups.kernel.nunique()==counts).all()
    from cross47 import combine
    from scipy.special import expit
    for (name,r,k),rows in groups:
        _,mode,case,width = name.split('/')
        mask = BLOCK[r]==k
        assert len(rows)==int(width)
        if case!='any':
            assert (rows.nr==int(case)).all() and (rows.kr==int(case)).all()
        def mix(a,b,g):
            return combine(a,b,expit((4-g)/.35),mode)
        gate = catalog['pair/density/1-1']
        held = []
        for row in rows.itertuples():
            u,v = data[row.net,row.nr,row.nr,0],data[row.kernel,row.kr,row.kr,0]
            valid = mix(*[q.inner[r,k,~mask] for q in (u,v,gate)])
            np.testing.assert_allclose(objective(valid,y[~mask,None],GRADE).mean(),row.cost,atol=2.e-6)
            held.append(mix(*[q.outer[r,mask,:2] for q in (u,v,gate)]))
        np.testing.assert_allclose(rep[name][r,mask],np.mean(held,axis=0),atol=3.e-6)
    print('All scores, inner selections and held-out pairing predictions match.')


def html_check():
    report = (OUT/'index.html').read_text(encoding='utf-8')
    for href in re.findall(r'href="([^"]+)"',report):
        if href.startswith('#'):
            assert 'id="'+href[1:]+'"' in report
        else:
            assert (OUT/href).is_file()
    assert 'NaN' not in report and '<script src' not in report
    raw = re.search(r'<script id="data" type="application/json">(.*?)</script>',report,re.S)[1]
    model = json.loads(raw)
    assert len(model['codes'])==125 and sum(model['duration'])==14
    assert set(model['codes']).isdisjoint({f'R{i+1:03d}' for i in REMOVED})
    stub = """
    const fields={data:{textContent:JSON.stringify(PAYLOAD)}};
    const document={getElementById(id){return fields[id]??={selectedIndex:0}},querySelectorAll(){return []}};
    for(let id of ['first','second'])document.getElementById(id).value=Object.keys(PAYLOAD.scores)[0];
    """
    test = """
    for(let method of Object.keys(data.scores)){
      el('first').value=method;
      for(let j of [0,1]) for(let i of [0,1,2]){
        el('apath').selectedIndex=j;el('duration').selectedIndex=i;redraw();
        if((el('aplot').innerHTML.match(/<circle/g)||[]).length!==[125,14,111][i])throw Error(method);
        if(el('ascore').textContent.includes('NaN'))throw Error(method);
      }
    }
    """
    script = re.search(r'<script>(.*?)</script>',report,re.S)[1]
    if shutil.which('node'):
        subprocess.run(['node','-'],input='const PAYLOAD='+raw+';\n'+stub+script+test,
                       encoding='utf-8',check=True)
        print('Tested both channels, every method and duration filter with a local DOM stub.')
    print('Verified report data and links.')


if __name__=='__main__':
    curves()
    decisions(training())
    html_check()
