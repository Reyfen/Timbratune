"""Audit sensitivity to listener composition. No voice or vote is excluded from training."""
from itertools import product
import numpy as np
import pandas as pd
from grid import ROOT,BANDS,OUT,population
from assess import weight_info


def votes():
    d = pd.read_csv(OUT/'vi.tsv',sep='\t')
    raw = 8-d['thick-thin'].str.split('-',expand=True).to_numpy(float)
    assert raw.shape==(130,4)
    np.testing.assert_allclose(raw.mean(1),population('weight').weight)
    return raw


def groups(v):
    ref = np.digitize(v.mean(1),BANDS)
    each = np.digitize(v,BANDS)
    keep = np.digitize((v.sum(1,keepdims=True)-v)/3,BANDS)
    robust = (keep==ref[:,None]).all(1)
    majority = (each==ref[:,None]).sum(1)>=3
    # Finite resampling of the four observed votes, with replacement.
    # This measures sensitivity to their relative weights only.
    ix = np.array(list(product(range(4),repeat=4)))
    resampled = np.digitize(v[:,ix].mean(2),BANDS)
    prob = np.eye(3)[resampled].mean(1)
    long,rare = weight_info()
    return ref,prob,dict(all=np.ones(len(v),bool),stable=robust,fragile=~robust,
                         majority=majority,unanimous=(each==ref[:,None]).all(1),
                         long=long,rare=rare,rare_stable=rare&robust,
                         light=ref==0,light_stable=(ref==0)&robust,very_light=v.mean(1)<2.8)


def run():
    v = votes()
    ref,prob,subsets = groups(v)
    with np.load(ROOT/'unseen-scores.npz') as raw:
        scores = {k:raw[k] for k in ['032','040','prior','hard']}
    rows = []
    for model,z in scores.items():
        legacy = model in ['032','040']
        pred = np.digitize(z,[10.,12.5] if legacy else BANDS)
        if legacy:
            pred[(z<0)|(z>=20)|~np.isfinite(z)] = -1
        for scene,cols in [('original',[0]),('medium',[1]),('reserved',list(range(15,25)))]:
            for name,use in subsets.items():
                a = pred[use][:,cols]
                g = ref[use,None]
                y = v[use].mean(1,keepdims=True)
                agreement = prob[use][np.arange(use.sum())[:,None],a]*(a>=0)
                offset = abs(z[use][:,cols]-y)
                rows.append(dict(model=model,scene=scene,subset=name,people=use.sum(),n=a.size,
                          correct=(a==g).sum(),light=(a==0).sum(),middle=(a==1).sum(),heavy=(a==2).sum(),
                          reversed=((abs(a-g)==2)&(a>=0)).sum(),invalid=(a<0).sum(),
                          expected=agreement.mean() if a.size else np.nan,
                          mae=offset.mean() if not legacy and a.size else np.nan))
    df = pd.DataFrame(rows)
    df.to_csv(ROOT/'consensus.csv',index=False)
    print(df.query("model=='hard' and scene=='original'").round(3).to_string(index=False))
    print(df.query("model in ['032','prior','hard'] and subset in ['stable','light_stable','rare_stable','very_light']").pivot(
          index=['model','subset'],columns='scene',values='correct').to_string())


if __name__=='__main__':
    run()
