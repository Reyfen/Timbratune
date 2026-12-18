"""Kernel half of the 0.4.7 continuous penalty grid. Save the final inference parameters too."""
import numpy as np
from scipy.optimize import minimize
from scipy.linalg import solve_triangular
from panel47 import Outputs,weight,factors,UNIT
from kernel47 import matrix


def fit(u,t,y,seconds,rule,settings,reg,pair,checkpoint=None):
    mu,sd = u.mean(0),u.std(0).clip(.01)
    x = ((u-mu)/sd).clip(-5,5)
    z = ((t-mu)/sd).clip(-5,5)
    L = np.linalg.cholesky(matrix(x,x)+np.eye(len(x))*1.e-7)
    T = solve_triangular(L,matrix(z,x).T,lower=True,check_finite=False).T
    target = np.repeat(y,2)
    start = np.r_[y.mean(),np.zeros(len(x))]
    output,params = [],[]
    for key in settings:
        direction = factors(target,key)
        wt = weight(y,seconds,rule,key[2]).repeat(2)/UNIT
        def fn(par):
            p = par[0]+L@par[1:]
            e = p-target
            sign = np.sign(e)
            w = wt*(1+sign*direction)
            d = np.maximum(0,abs(e)-.125)
            m = np.minimum(.5,d)
            loss = w@(2*m*(d-.5*m)+.04*d*d)+.5*reg*(par[1:]@par[1:])
            grad = w*sign*(2*m+.08*d)
            gap = p[::2]-p[1::2]
            loss += .5*pair*(gap@gap)
            grad[::2] += pair*gap
            grad[1::2] -= pair*gap
            result = np.empty_like(par)
            result[0] = grad.sum()
            result[1:] = L.T@grad+reg*par[1:]
            return loss,result
        best = minimize(fn,start,jac=True,method='L-BFGS-B',options={'ftol':1.e-9,'gtol':1.e-6,'maxiter':350})
        if not best.success:
            raise RuntimeError(best.message)
        output.append(best.x[0]+T@best.x[1:])
        if checkpoint is not None:
            params.append(np.r_[best.x[0],solve_triangular(L.T,best.x[1:],check_finite=False)])
    if checkpoint is not None:
        checkpoint.update(mean=mu,sd=sd,basis=x,coeff=np.stack(params))
    return np.array(output).clip(1,7)


def run(x,base,items,settings,rule,device,reg=1.5,pair=2.):
    bundle = Outputs(settings)
    params = {}
    for job in items:
        _,r,_,_,arm,tr,train,test = job
        snap = {} if r<0 else None
        pred = fit(x[train],x[test],base['y'][tr],base['seconds'][tr],rule,settings,reg,pair,snap)
        bundle.put(job,pred)
        if snap:
            params.update({str(arm)+'_'+k:v for k,v in snap.items()})
    return bundle,params
