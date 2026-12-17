"""Cross the task, vowel and channel within the same singer. All models were fit on speech."""
import numpy as np
import pandas as pd
from vocalset import manifest,DIR
from portable import predict
from data45 import inputs as block,FOCUS
from challenge45 import saved
from grid import ROOT
from uncertainty import grouped_improvement


def load():
    meta = manifest()
    rows = []
    for i,r in meta.iterrows():
        with np.load(DIR/'inputs'/f'{i}.npz') as raw:
            assert raw['key'].item()==r.path
            rows.append({k:raw[k] for k in raw.files if k not in ('key','seconds')})
    data = {k:np.vstack([v[k] for v in rows]) for k in rows[0]}
    return meta,data


def run():
    meta,data = load()
    scores = predict('breath',data['breath'])
    scores['fixed045'] = data['dsp'][:,3]
    scores['focused045'] = saved(block(data,FOCUS['breath']),'focus-breath').ravel()
    check(meta,data,scores,'vowels.csv')


def check(meta,data,scores,dest):
    meta['row'] = np.arange(len(meta))
    pairs = meta[meta.tech=='breathy'].merge(meta[meta.tech=='straight'],on=['person','task'])
    assert len(pairs)==1000 and pairs.person.nunique()==20
    a,b = pairs.row_x.to_numpy()*2,pairs.row_y.to_numpy()*2
    who = pairs.person.to_numpy()
    pitch = data['pitch'][:,0]
    near = abs(pitch[a]-pitch[b])*12<=2
    same = pairs.vowel_x.to_numpy()==pairs.vowel_y.to_numpy()
    rows = []
    for path,i,j in [('original',0,0),('medium',1,1),('breathy_sim',1,0),('straight_sim',0,1)]:
        def hit(method):
            v = scores[method]
            return v[a+i]>v[b+j]
        for kind,mask in [('same',same),('different',~same),('different_near_pitch',~same&near)]:
            for name in scores:
                stats = grouped_improvement(who,mask,hit(name),hit('fixed045'))
                rows.append(dict(path=path,subset=kind,method=name,**stats))
    df = pd.DataFrame(rows)
    df.to_csv(ROOT/dest,index=False)
    if dest=='vowels.csv':
        print(df.query("method=='ridge'").round(3).to_string(index=False))
    return df


if __name__=='__main__':
    run()
