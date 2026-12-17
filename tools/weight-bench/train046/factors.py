"""Descriptive paired changes over all other grid settings, including method family."""
import numpy as np
import pandas as pd
from grid import FACTORS,GRID,ROOT,TARGETS
from assess import FAMILIES


def effects(target):
    x = pd.read_csv(ROOT/f'{target}-screen.csv')
    keys = [*FACTORS[target],'method']
    assert not x.duplicated(keys).any() and len(x)==len(GRID[target])*len(FAMILIES)
    rows = []
    for field in keys:
        match = [k for k in keys if k!=field]
        for j,(value,part) in enumerate(x.groupby(field,sort=False)):
            a = part.set_index(match).sort_index()
            if j==0:
                ref = a
            assert a.index.equals(ref.index)
            val = dict(target=target,factor=field,setting=value,n=len(a),drift=a.drift.mean())
            for key in ['o','s']:
                for metric in ['rho','mae','correct','balanced','light','false_light','long','opposite']:
                    name = key+'_'+metric
                    if name in x:
                        val[name] = a[name].mean()
                        val[name+'_diff'] = (a[name]-ref[name]).mean()
                delta = (a[key+'_mae']-ref[key+'_mae'])
                val[key+'_win'] = (delta< -1.e-7).mean()
            rows.append(val)
    return rows


if __name__=='__main__':
    data = pd.DataFrame([row for key in TARGETS for row in effects(key)])
    data.to_csv(ROOT/'factor-effects.csv',index=False)
    print(data.query("target=='weight'")[['factor','setting','n','o_correct','s_correct','o_light',
          's_light','o_mae','s_mae','o_win','s_win','drift']].round(3).to_string(index=False))
