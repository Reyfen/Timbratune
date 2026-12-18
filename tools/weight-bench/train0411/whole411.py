"""Additional full-duration charts for the review. Blind choices used the short views."""
import numpy as np
from blind411 import FOLDER,ROOT
from light_plots46 import spectrogram,colors
from light_audio46 import waves,FS
import pandas as pd


def charts():
    for t in pd.read_csv(ROOT/'pairs.csv').itertuples():
        for side,i,duration in [('L',t.left,t.secondsL),('R',t.right,t.secondsR)]:
            file = FOLDER/f'{t.trial}-whole-{side}.png'
            if file.exists():
                continue
            x = list(waves(i))[t.path]
            seconds = len(x)/FS
            assert abs(seconds-duration)<.01
            times = np.linspace(0,seconds,1400,endpoint=False)
            colors(spectrogram(x,times)).save(file)
    print('Full duration review tiles',len(list(FOLDER.glob('*-whole-*.png'))))


if __name__=='__main__':
    charts()
