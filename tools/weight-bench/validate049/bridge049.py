"""Evaluate the link between the two human scales on overlapping development readers only."""
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from freeze import DEST,OUT
from external049 import votes,direction
from panel47 import KEEP,IX


def bridge():
    ratings = pd.read_csv(OUT/'vi.tsv',sep='\t').iloc[KEEP].copy()
    ratings.index = ratings.wav_path.str.split('/').str[2]
    with np.load(OUT/'weight047/base.npz') as prev:
        ratings['st'] = 12*prev['a'][IX[KEEP,0],0]
    ratings['weight'] = 8-ratings['thick-thin'].str.split('-',expand=True).astype(float).mean(1)
    x = ratings.join(votes(),how='inner')
    available = pd.read_csv(DEST/'readers.csv',dtype={'speaker_id':str})
    assert not set(x.index)&set(available.speaker_id)
    y = x.weight.to_numpy()
    f = x.st.to_numpy()
    dark = -x.bright.to_numpy()
    i,j = np.where(dark[None,:]-dark[:,None]>=1.)
    near = abs(f[i]-f[j])<=2
    r = rankdata(np.c_[y,dark,-f],axis=0)
    z = (f-f.mean())/f.std()
    h = np.column_stack([np.ones(len(z)),z,z*z])
    partial = r-h@np.linalg.lstsq(h,r,rcond=None)[0]
    e = direction(y[j]-y[i])
    rows = dict(overlap=len(x),rho=np.corrcoef(r,rowvar=False)[0,1],
                pitch=np.corrcoef(r,rowvar=False)[0,2],
                adjusted=np.corrcoef(partial,rowvar=False)[0,1],
                pairs=len(e),agreement=e.mean(),near=near.sum(),near_agreement=e[near].mean())
    print(rows)
    pd.DataFrame([rows]).to_csv(DEST/'bridge.csv',index=False)


if __name__=='__main__':
    bridge()
