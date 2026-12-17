"""What if someone switches microphone mid-practice? Test a speech-only model on other singers."""
import numpy as np
import pandas as pd
from common import features
from grid import ROOT,OUT
from frozen46 import infer
from accuracy import design


def run():
    x = np.load(OUT/'weight043/song-acoustics.npy').astype(float)
    inputs = features('sing')
    assert np.corrcoef(inputs['frames'][:,1],2**x[:,0])[0,1]>.98
    scores = infer(x,inputs['reduced'])
    pairs = design()
    a = 2*(6*pairs.person+pairs.song1-1).to_numpy()
    b = 2*(6*pairs.person+pairs.song2-1).to_numpy()
    z = scores['pair']
    with np.load(ROOT/'song-transfer.npz') as prev:
        np.testing.assert_allclose(np.c_[z[a]-z[b],z[a+1]-z[b+1]],prev['acoustic_all'],atol=.00005)
    y = pairs.gap.values
    use = abs(y)>1.e-6
    large = abs(y)>=1
    rows = []
    for model in ['prior','selected','pair']:
        z = scores[model]
        repeat = abs(z[::2]-z[1::2])
        for setting,i,j in [('original',0,0),('medium',1,1),('first_sim',1,0),('second_sim',0,1)]:
            delta = z[a+i]-z[b+j]
            right = delta*y>0
            rows.append(dict(model=model,setting=setting,n=use.sum(),correct=right[use].sum(),
                             large=large.sum(),reversed=(~right&large).sum(),
                             same_gap=np.median(repeat),same_p90=np.quantile(repeat,.90),
                             same_over_half=(repeat>=.5).sum()))
    result = pd.DataFrame(rows)
    result.to_csv(ROOT/'switch.csv',index=False)
    print(result.round(3).to_string(index=False))


if __name__=='__main__':
    run()
