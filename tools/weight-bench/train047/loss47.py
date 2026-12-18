"""Continuous costs in listener points, increasing from light to heavy."""
import numpy as np
from source47 import D

# amplitude, tolerance, quadratic tail, knee, emphasis on clear peripheral readings
COSTS = dict(square=(0.,0.,1.,0.,0.),smooth=(0.,0.,.08,.50,0.),tolerant=(0.,.125,.08,.50,0.),
             mild=(.30,.125,.08,.50,0.),sketch=(.60,.125,.08,.50,0.),strong=(.82,.125,.08,.50,0.),
             noflat=(.60,0.,.08,.50,0.),wide=(.60,.25,.08,.50,0.),robust=(.60,.125,0.,.35,0.),
             l2edge=(.60,.125,1.,0.,0.),tail=(.60,.125,.08,.50,1.),spread=(0.,.125,.08,.50,1.))


def point(p,y,key='sketch',grad=False):
    a,t,q,k,w = COSTS[key]
    e = p-y
    u = np.maximum(0,abs(e)-t)
    m = np.minimum(k,u)
    factor = (1+a*np.sign(e)*np.tanh((4-y)/.70))*(1+w*(1-np.exp(-((y-4)/.90)**2)))
    value = factor*(m*(u-.5*m)/max(.001,k)+.5*q*u*u)
    if not grad:
        return value
    return value, factor*np.sign(e)*(m/max(.001,k)+q*u)


def density(y):
    # A continuous alternative to the former reciprocal three-category frequency.
    z = np.exp(-.5*((y[:,None]-y[None,:])/.48)**2).mean(1)
    w = 1/np.maximum(z,.14)
    return w/w.mean()


def trial_weights(y,seconds,rule):
    # Modest emphasis on long recordings. The training sample contains only two long light voices.
    w = .78+.22*np.clip(seconds/10,0,1)
    if rule=='density':
        w *= density(y)
    if rule=='duration':
        w *= (.35+.65*np.clip(seconds/10,0,1))
    return w/w.mean()


if __name__=='__main__':
    for y in [2.75,3.,3.39,3.4,4.,4.6,5.,5.25]:
        print(y,point(np.array([y-.6,y-.01,y,y+.01,y+.6]),y).round(5))
