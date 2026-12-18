"""Quantify label-selection effects using every disjoint split of four listener votes.
These diagnostics neither revise reference scores nor fit a predictor."""
from itertools import combinations
import numpy as np
import pandas as pd
from matrix46 import load
from cohorts47 import S,read


def splits(v,n):
    choose = np.array(list(combinations(range(4),n)))
    x = v[:,choose].mean(2)
    y = (v.sum(1,keepdims=True)-x*n)/(4-n)
    return x,y


def review(v,a):
    rows = []
    rng = np.random.default_rng(74471)
    draw = rng.integers(0,len(v),size=(5000,len(v)))
    for n in [1,2,3]:
        x,y = splits(v,n)
        pred = np.broadcast_to(a.score.values[:,None],x.shape)
        for tag,test,direction in [('light',x<3.4,1),('heavy',x>=4.6,-1),('light_end',x<4,1),
                  ('heavy_end',x>4,-1),('clear_light',x<=3,1),('clear_heavy',x>=5,-1),
                  ('very_light',x<2.8,1),('very_heavy',x>=5.2,-1)]:
            # Average across equally frequent vote splits, counting each eligible selection.
            # Report split count and distinct people separately.
            gap = (pred-y)*direction
            def summary(weight):
                vals = (weight*test).sum(1)
                return vals.sum()/test.sum()
            denom = test.sum(1)[draw].sum(1)
            boots = (gap*test).sum(1)[draw].sum(1)
            lo,hi = np.quantile(boots[denom>0]/denom[denom>0],[.025,.975])
            rows.append(dict(screener=n,group=tag,votes=test.sum(),people=test.any(1).sum(),
                     first=summary(x),remaining=summary(y),model=summary(pred),
                     inward_others=summary((y-x)*direction),inward_model=summary((pred-x)*direction),
                     excess_inward=summary(gap),lo=lo,hi=hi))
    df = pd.DataFrame(rows)
    df.to_csv(S/'split-votes.csv',index=False)
    print(df.query("screener==2").round(3).to_string(index=False))


def selection(v,a):
    # All choices of votes that could screen each reader independently. The remaining votes
    # estimate thickness on the same pair without sharing a vote with the screen.
    pairs = read('matched-reader-list').query("contrast=='higher_smaller'")
    first = a.set_index('code').number.loc[pairs['first']].values
    second = a.set_index('code').number.loc[pairs['second']].values
    rng = np.random.default_rng(441728)
    w = rng.multinomial(len(a),np.full(len(a),1/len(a)),4000)
    boot = w[:,first]*w[:,second]
    records = []
    for n in [1,2,3]:
        x,y = splits(v,n)
        for tag,keep in [('below_neutral',x<4),('above_neutral',x>4),('all',x>0),
                         ('light',x<3.4),('middle',abs(x-4)<.6)]:
            wt = keep.mean(1)
            overall = wt[first]*wt[second]
            conditional = lambda votes:(votes*keep).sum(1)/keep.sum(1).clip(1)
            delta = lambda z:z[first]-z[second]
            screen = delta(conditional(x))
            other = delta(conditional(y))
            pred = delta(a.score.values)
            ave = lambda z:np.average(z,weights=overall)
            num = boot@(overall*(pred-other))
            denom = boot@overall
            lo,hi = np.quantile(num[denom>0]/denom[denom>0],[.025,.975])
            records.append(dict(n=n,scope=tag,overlap=(overall>0).sum(),effective_choices=overall.sum(),
                 screener=ave(screen),unused=ave(other),model=ave(pred),excess=ave(pred-other),lo=lo,hi=hi))
    result = pd.DataFrame(records)
    result.to_csv(S/'selection.csv',index=False)
    print(result.query("scope=='below_neutral'").round(3).to_string(index=False))


def shrink(v,d):
    results = []
    for j,g in d.groupby('path'):
        y = g.ref.values
        assert np.array_equal(y,v.mean(1))
        for tag,test in [('all',y>0),('light',y<3.4),('heavy',y>=4.6),('near',g.near.values),
                         ('stable_light',g.stable_light.values),('strict_light',(y<3.4)&(y>=2.8)),
                         ('strict_heavy',(y>=4.6)&(y<5.2)),('very_heavy',y>=5.2),('very_light',y<2.8),
                         ('medium',(y>=3.4)&(y<4.6)),('long',g.seconds.values>=10)]:
            for name in ['score','baseline','harmonic','acoustic']:
                p = g[name].values
                ref = y[test]
                pred = p[test]
                diff = pred-ref
                toward = diff*np.sign(4-ref)
                results.append(dict(path=j,group=tag,model=name,n=test.sum(),
                         reader_mean=ref.mean(),prediction_mean=pred.mean(),
                         mean_inward=toward.mean(),closer=(abs(pred-4)<abs(ref-4)).sum(),
                         mae=abs(diff).mean(),mae90=np.quantile(abs(diff),.90),
                         inward=(toward>0).sum(),outward=(toward<0).sum(),
                         large=(abs(diff)>1).sum(),actual_sd=ref.std(),model_sd=pred.std()))
    pd.DataFrame(results).to_csv(S/'shrinkage.csv',index=False)


def main():
    v,_ = load()
    d = read('readers')
    a = d[d.path==0]
    review(v,a)
    selection(v,a)
    shrink(v,d)


if __name__=='__main__':
    main()
