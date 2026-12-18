"""Diagnostic orderings of measured cues without estimating or adjusting a single rating."""
import numpy as np
import pandas as pd
from cohorts47 import read,S,group
from matrix46 import load
from split47 import splits

# Sign is the expected direction of larger values on the lighter of two recordings.
SIGN = dict(score=-1,acoustic=-1,harmonic=-1,pitch=1,size=-1,h12=1,corrected12=1,h1rel=1,
            standard_corrected=1,lp12=1,lp20=1,tilt=-1,hf_ratio=-1)


def matrix(row,col,k):
    delta = (row[k].values[:,None]-col[k].values)*SIGN[k]
    return .5+.5*np.sign(delta)


def compare(g,j):
    rows = []
    rng = np.random.default_rng(9987)
    for name,i,k in [('near',group(g,'all_light'),group(g,'all_nearby')),
                     ('broad',group(g,'all_light'),group(g,'all_medium')),
                     ('heavy',(g.ref.values>4)&(g.ref.values<4.6),group(g,'all_heavy'))]:
        cut = 4.6 if name=='heavy' else 3.4
        for stable in [False,True]:
            u = g[i&(g.drop_max<cut)] if stable else g[i]
            v = g[k&(g.drop_min>=cut)] if stable else g[k]
            assert u.ref.max()<v.ref.min()
            def weights(n):
                return rng.multinomial(n,np.full(n,1/n),5000)
            a,b = weights(len(u)),weights(len(v))
            model = matrix(u,v,'score')
            for key in SIGN:
                cue = matrix(u,v,key)
                ok = np.isfinite(cue)
                win = (cue>model)&ok
                loss = (cue<model)&ok
                change = cue-model
                margin = np.nan_to_num(change)
                boots = ((a@margin)*b).sum(1)/((a@ok)*b).sum(1).clip(1)
                lo,hi = np.quantile(boots,[.025,.975])
                leave = [np.nanmean(np.delete(change,i,axis=axis)) for axis,n in enumerate(change.shape) for i in range(n)]
                rows.append(dict(path=j,group=name,stable=stable,metric=key,n=len(u),m=len(v),pairs=ok.sum(),
                    hits=np.nansum(cue),score=np.nanmean(cue),model=model[ok].mean(),gain=np.nanmean(change),
                    lo=lo,hi=hi,recover=win.sum(),lose=loss.sum(),one_min=min(leave),one_max=max(leave)))
                if key=='corrected12' and name=='near':
                    x,y = np.where(ok)
                    pairs = pd.DataFrame(dict(one=u.code.values[x],two=v.code.values[y],model=model[x,y],
                                    harmonic=cue[x,y],hz=u.pitch.values[x]-v.pitch.values[y],
                                    size=u['size'].values[x]-v['size'].values[y]))
                    pairs.to_csv(S/f'cue-overlap-{j}-{int(stable)}.csv',index=False)
    return rows


def channels():
    a = read('readers').query('path==0')
    v = read('effects')
    assert (a.code.values==v.code.values).all()
    rows = []
    i = group(a,'all_light')
    j = group(a,'all_nearby')
    for tag in [n[6:] for n in v if n.startswith('model_')]:
        for stable in [False,True]:
            use = v['valid_'+tag].values.copy()
            if stable:
                use &= a.stable.values
            u,w = i&use,j&use
            result = {}
            for key in ['model','lp16','h1r']:
                z = v[key+'_'+tag].values
                delta = (z[u,None]-z[w])*(-1 if key=='model' else 1)
                result[key] = (.5+.5*np.sign(delta)).mean()
            rows.append(dict(case=tag,stable=stable,n=u.sum(),m=w.sum(),**result))
    return pd.DataFrame(rows)


def vote_screen(g,v):
    # Compare against a different pair of votes after selecting the lower end.
    # This cannot independently validate effect sizes discovered using all four.
    x,y = splits(v,2)
    a,b = np.triu_indices(len(g),1)
    screen = np.maximum(x[a,:,None],x[b,None,:])<4
    diff = np.sign(y[a,:,None]-y[b,None,:])
    # Ignore ties only in the held-out votes, retaining all screening combinations.
    rows = []
    for key in SIGN:
        z = g[key].values
        pred = -SIGN[key]*np.sign(z[a]-z[b])[:,None,None]
        use = screen&(diff!=0)&np.isfinite(pred)
        score = .5+.5*pred*diff
        rows.append(dict(path=g.path.iloc[0],metric=key,pairs=use.any((1,2)).sum(),
                         comparisons=use.sum(),rate=score[use].mean()))
    return rows


if __name__=='__main__':
    d = read('readers')
    v,_ = load()
    tables = pd.DataFrame([row for j,g in d.groupby('path') for row in compare(g,j)])
    tables.to_csv(S/'cue-ranking.csv',index=False)
    channels().to_csv(S/'cue-channel.csv',index=False)
    pd.DataFrame([r for _,g in d.groupby('path') for r in vote_screen(g,v)]).to_csv(S/'cue-votes.csv',index=False)
    print(tables.query("metric=='corrected12'").round(3).to_string(index=False))
