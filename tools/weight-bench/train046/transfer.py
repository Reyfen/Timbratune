"""Audit new speech data with frozen specialists. Keep test-speaker recordings out of any refit."""
from itertools import combinations
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from grid import ROOT,PRIOR,population,save
from portable import predict
from data45 import inputs as block,FOCUS
from challenge45 import saved

DIR = ROOT/'avid'


def load():
    source = pd.read_csv(DIR/'Metadata_with_labels_PARA.csv').set_index('Filename')
    rows,values = [],[]
    for file in sorted((DIR/'records').glob('*.npz')):
        with np.load(file) as raw:
            name = raw['key'].item()
            assert raw['match']>.919
            row = source.loc[name]
            session,para,voice = name.split('_')[1:]
            rows.append(dict(key=name,who=row.Speaker_ID,session=session,para=para,
                             spl=row.L_eqAS,voice=voice.split('.')[0],
                             **{k:raw[k].item() for k in ['match','channel','seconds','support',
                                                          'pitch','periodic','c35','c50']}))
            values.append({k:raw[k] for k in ['contact','reduced','detail','noise','dsp','weight','envelope']})
    df = pd.DataFrame(rows)
    assert df.key.is_unique
    return df,{k:np.vstack([v[k] for v in values]) for k in values[0]}


def pair_indices(df):
    return np.array([p for _,rows in df.groupby(['who','session','para'])
                     for p in combinations(rows.index,2)]).T


def summarize(df,methods,label,tag):
    a,b = pair_indices(df)
    change = df[label].values[a]-df[label].values[b]
    large = abs(change)>=.05
    near = abs(12*np.log2(df.pitch.values[a]/df.pitch.values[b]))<=2
    result = []
    for name,p in methods.items():
        v = p.reshape(-1,2)
        for mic in range(2):
            h = v[:,mic]
            corr = spearmanr(h,df[label]).statistic
            local = [spearmanr(h[g.index],g[label]).statistic for _,g in df.groupby('who') if len(g)>=4]
            hit = (h[a]-h[b])*change>0
            result.append(dict(label=label,subset=tag,model=name,mic=mic,n=len(df),rho=corr,
                               within=np.nanmedian(local),pairs=len(a),correct=hit.sum(),
                               large=large.sum(),large_right=hit[large].sum(),
                               similar_pitch=near.sum(),near_right=hit[near].sum(),
                               similar_large=(near&large).sum(),similar_large_right=hit[near&large].sum()))
    return pd.DataFrame(result)


def baseline():
    meta = population('contact')
    pred = np.load(ROOT/'contact-nested.npz')
    scores = []
    for k in pred.files:
        for j in range(2):
            h = pred[k][:,j]
            r = [spearmanr(h[g.index],g.contact).statistic for _,g in meta.groupby('speaker')]
            scores.append(dict(model=k,mic=j,within=np.nanmedian(r),positive=(np.array(r)>0).sum()))
    pd.DataFrame(scores).to_csv(ROOT/'contact-within.csv',index=False)


def fit_differences(df,x,y):
    # Compare matched attempts. No baseline is anchored to the user's first voice.
    a,b = pair_indices(df)
    train = (df.who.values[a]<=30)
    assert np.array_equal(train,df.who.values[b]<=30)
    a,b = a[train],b[train]
    ids = np.r_[a,b]
    js = np.r_[b,a]
    z = x.reshape(len(df),2,-1)
    delta = (z[ids]-z[js]).reshape(len(ids)*2,-1)
    target = (y[ids]-y[js]).repeat(2)
    model = make_pipeline(StandardScaler(with_mean=False),Ridge(alpha=2*len(target),fit_intercept=False))
    return model.fit(delta,target).predict(x)


def main():
    baseline()
    df,data = load()
    print(len(df),df.who.nunique(),df.channel.value_counts().to_dict(),flush=True)
    print(df[['match','seconds','periodic','c35','c50']].describe().round(4),flush=True)
    p = predict('contact',data['contact'])
    p['focused045'] = saved(block(data,FOCUS['contact']),'focus-contact').ravel()
    p['fixed045'] = data['dsp'][:,4]
    p['pitch'] = df.pitch.values.repeat(2)
    p['level_reference'] = df.spl.values.repeat(2)
    result = [summarize(df,p,target,'external') for target in ['c35','c50']]
    for name,x in [('source',block(data,FOCUS['contact'])),
                   ('aligned',data['contact'][:,[0,54,108,140,196]].reshape(2*len(df),-1)),
                   ('cycle_features',data['contact'][:,::18].reshape(2*len(df),-1)),
                   ('weight',data['weight'][:,[0,26,45,68]].reshape(2*len(df),-1))]:
        p['paired_'+name] = fit_differences(df,x,df.c35.to_numpy())
    te = df.who.values>30
    test = {k:v[te.repeat(2)] for k,v in p.items()}
    for target in ['c35','c50']:
        result.append(summarize(df.loc[te].reset_index(drop=True),test,target,'heldout'))
    save(ROOT/'avid-scores.npz',**p)
    df.to_csv(ROOT/'avid-coverage.csv',index=False)
    report = pd.concat(result,ignore_index=True)
    report.to_csv(ROOT/'avid-results.csv',index=False)
    print(report.query("label=='c35' and mic==0").round(3).to_string(index=False),flush=True)


if __name__=='__main__':
    main()
