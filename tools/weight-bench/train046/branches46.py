"""Identify the source of large errors on measured responses. Exploratory after room evaluation."""
import numpy as np
import pandas as pd
from grid import ROOT,save
from unseen_rooms import assemble,TEST,NAMES,EXTRA,DIR
from channel_fit import evaluate
from room_fit import routing


def run():
    data,y,_ = assemble()
    names = NAMES+EXTRA+TEST
    scores = routing(data,True,DIR,names,'diagnostic-detector.csv',diagnose=True)
    with np.load(ROOT/'unseen-scores.npz') as prev:
        np.testing.assert_allclose(scores['hard'],prev['hard'],atol=1.e-6)
        for key in ['prior','prior_acoustic','prior_harmonics','measured_acoustic','measured_harmonics']:
            scores[key] = prev[key]
    save(ROOT/'branches-scores.npz',**scores)
    evaluate(scores,1+6*y,names,'branches.csv')
    df = pd.read_csv(ROOT/'branches.csv')
    for conditions in [['original','medium'],EXTRA[:2],TEST]:
        sub = df[df.condition.isin(conditions)]
        stat = sub.groupby('model').agg(dict(correct='sum',light='sum',false_light='sum',
                    long='sum',rare='sum',reversed='sum',flips='sum',mae='mean',balanced='mean'))
        print(conditions[0],stat.round(3).to_string(),sep='\n')


if __name__=='__main__':
    run()
