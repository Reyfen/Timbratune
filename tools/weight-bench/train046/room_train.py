"""Follow-up after the synthetic trial. Each held-out reader has two unique measured responses."""
import numpy as np
import torch
from room_fit import inputs,routing,interval,ARMS
from channels import NAMES
from rooms import EXTRA,DIR,assignment
from channel_fit import compare,evaluate
from grid import ROOT,save


if __name__=='__main__':
    torch.set_num_threads(1)
    data,y,long = inputs()
    assert len(set(assignment().ravel()))==260
    arms = dict(ARMS,measured=[10,11],plus=[0,1,7,8,10,11])
    scores = compare(data,y,long,NAMES+EXTRA,arms,DIR)
    scores.update(routing(data,True))
    save(ROOT/'measured-scores.npz',**scores)
    evaluate(scores,1+6*y,NAMES+EXTRA,'measured.csv')
    interval(scores,y,['measured','plus','soft','hard'],'measured-intervals.csv')
