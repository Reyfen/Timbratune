"""Make filterable aggregate tables with explicit counts. Always exclude per-voice inputs."""
import numpy as np
import pandas as pd
from grid import ROOT,TARGETS,GRID,population


def export():
    grid,cross = [],[]
    for key in TARGETS:
        frame = pd.read_csv(ROOT/f'{key}-screen.csv')
        frame.insert(0,'target',key)
        frame.insert(1,'recordings',len(population(key)))
        assert frame.groupby('config').method.nunique().eq(9).all()
        grid.append(frame)
        n = len(GRID[key])
        with np.load(ROOT/f'asymmetric/{key}.npz') as raw:
            test,train = np.indices((n,n))
            data = dict(target=key,method='ridge',train_config=train.ravel(),test_config=test.ravel(),
                        matched=(train==test).ravel(),original_mae=raw['mae'][0].ravel(),
                        simulated_mae=raw['mae'][1].ravel())
            if key=='weight':
                for i,channel in enumerate(['original','simulated']):
                    data[channel+'_correct'] = raw['correct'][i].astype(int).ravel()
        cross.append(pd.DataFrame(data))
    full = pd.concat(grid,ignore_index=True)
    full.columns = [k.replace('o_','original_',1) if k.startswith('o_') else
                    k.replace('s_','simulated_',1) if k.startswith('s_') else k for k in full.columns]
    all_pairs = pd.concat(cross,ignore_index=True)
    assert len(full)==8910 and len(all_pairs)==214164 and all_pairs.matched.sum()==990
    for name,rows in [('comparisons-8910',full),('preprocessing-214164',all_pairs)]:
        rows.to_csv(ROOT/(name+'.csv'),index=False,float_format='%.7g',encoding='utf-8-sig')
        print(name,len(rows))


if __name__=='__main__':
    export()
