"""Cross the train and test transformations for all five networks, without tuning on test voices."""
import argparse
import time
import numpy as np
import pandas as pd
import torch
from torch.nn import functional as F
from grid import ROOT,GRID,TARGETS,inputs,folds,save,population
from classical import SPLITS
from nets import setup,crossfit,NAMES,ARCH
from assess import loss,metrics

DIR = ROOT/'crossnet'


class Replay:
    """Hold only validation predictions for this training configuration, all queries."""
    def __init__(self,x,group,kind):
        self.x = x
        self.group = group
        self.kind = kind
        self.start = 0
        self.p = np.full((6,len(group),x.shape[1]),np.nan,np.float32)

    def __call__(self,train,spec,params,seeds):
        # A given mask holds out either one outer group or two groups for
        # inner scoring. Only send those examples through the fitted weights.
        dev = self.x.device
        n = len(train)
        m = self.x.shape[1]
        width = max((~train).sum(1))
        ids = np.stack([np.resize(np.flatnonzero(~row),width) for row in train])
        query = self.x[torch.as_tensor(ids,device=dev)].reshape(n,-1,self.x.shape[2])
        def u(name):
            return torch.as_tensor(spec[name],device=dev,dtype=torch.float32)
        mean,sd = u('mean')[:,None],u('sd')[:,None]
        loc,scale = u('loc'),u('spread')
        affine = u('affine')
        result = []
        # Bound peak allocations on the local 6 GB card.
        step = max(256,15000000//(max(ARCH[self.kind])*seeds*n))
        for raw in query.split(step,dim=1):
            z = ((raw-mean)/sd).clamp(-4,4).repeat_interleave(seeds,dim=0)
            for i in range(0,len(params),2):
                z = torch.baddbmm(params[i+1],z,params[i])
                if i+2<len(params):
                    z = F.silu(z)
            score = z[:,:,0].reshape(n,seeds,-1).mean(1)*scale
            if self.kind=='residual':
                score += raw[:,:,0]*affine[:,:1]+affine[:,1:]
            else:
                score += loc
            result.append(score)
        raw = torch.cat(result,1).reshape(n,width,m).cpu().numpy()
        assert np.isfinite(raw).all()
        for i,row in enumerate(train):
            split = SPLITS[self.start+i]
            count = (~row).sum()
            assert np.array_equal(~row,np.isin(self.group,split))
            for j in split:
                where = ids[i,:count]
                use = self.group[where]==j
                k = 0 if len(split)==1 else 1+sum(split)-j
                self.p[k,where[use]] = raw[i,:count][use]
        self.start += n


def evaluate(key,x,y,group,index,kind,device):
    out = Replay(x,group,kind)
    z = x[:,index].cpu().numpy().astype(float)
    ref,_ = crossfit(z,y.repeat(2),group,key,kind,device,inference=out)
    p = out.p
    assert out.start==len(SPLITS)
    np.testing.assert_allclose(p[:,:,index],ref,rtol=.00005,atol=.0002,equal_nan=True)
    with np.load(ROOT/f'nets/{key}/{index}.npz') as raw:
        np.testing.assert_allclose(ref,raw[kind],rtol=.00005,atol=.0002,equal_nan=True)
    # Identical on the diagonal down to the original packing precision.
    p[:,:,index] = ref
    scores = p.reshape(6,len(y),2,-1).transpose(0,3,1,2)
    costs = []
    for k in range(5):
        tr = group[::2]!=k
        assert np.isnan(scores[k+1][:,~tr]).all()
        costs.append(loss(scores[k+1][:,tr],y[tr],key))
    costs = np.stack(costs)
    assert np.isfinite(costs).all() and np.isfinite(scores[0]).all()
    return scores[0],costs


def experiment(key,device,limit=None):
    x,y = inputs(key)
    group = folds(key).repeat(2)
    x = x.reshape(2*len(y),*x.shape[2:])
    # All source features are stored at single precision. Check before moving.
    assert np.allclose(x,x.astype(np.float32),rtol=1.e-6)
    x = torch.as_tensor(x,device=device,dtype=torch.float32)
    start = time.monotonic()
    for i in range(limit or len(GRID[key])):
        dest = DIR/key/f'{i}.npz'
        if dest.exists():
            continue
        data = {}
        for kind in NAMES:
            pred,cost = evaluate(key,x,y,group,i,kind,device)
            data[kind] = pred
            data[kind+'_cost'] = cost
        save(dest,**data)
        if i%10==9 or i<3:
            print(key,i+1,len(GRID[key]),round(time.monotonic()-start,1),flush=True)


def report(key):
    y = population(key)[key].to_numpy()
    m = len(GRID[key])
    costs = np.zeros((len(NAMES),5,m,m))
    group = folds(key)
    rows = []
    for i in range(m):
        with np.load(DIR/key/f'{i}.npz') as raw:
            p = np.stack([raw[k] for k in NAMES])
            for j,name in enumerate(NAMES):
                costs[j,:,i] = raw[name+'_cost']
        score = metrics(p.reshape(-1,len(y),2),y,key)
        score.insert(0,'test_config',np.tile(np.arange(m),len(NAMES)))
        score.insert(0,'train_config',i)
        score.insert(0,'method',np.repeat(NAMES,m))
        score.insert(0,'target',key)
        rows.append(score)
    out = pd.concat(rows,ignore_index=True)
    out.to_csv(ROOT/f'{key}-crossnet-screen.csv',index=False,float_format='%.7g')
    pred,chosen = {},[]
    for k in range(5):
        te = group==k
        for match in [True,False]:
            c = np.where((np.eye(m,dtype=bool)==match)[None],costs[:,k],np.inf)
            for name in [*NAMES,'pooled']:
                cols = np.arange(len(NAMES)) if name=='pooled' else np.array([NAMES.index(name)])
                values = c[cols]
                ids = np.argsort(values.ravel(),kind='stable')[:25]
                methods,train,test = np.unravel_index(ids,values.shape)
                held = []
                for j,i,t in zip(cols[methods],train,test):
                    with np.load(DIR/key/f'{i}.npz') as raw:
                        held.append(raw[NAMES[j]][t,te])
                    chosen.append(dict(target=key,fold=k,group=name,matched=match,method=NAMES[j],
                                       train=i,test=t,cost=c[j,i,t]))
                for count in (1,25):
                    label = name+('_matched_' if match else '_crossed_')+str(count)
                    pred.setdefault(label,np.zeros((len(y),2)))[te] = np.mean(held[:count],0)
    pd.DataFrame(chosen).to_csv(ROOT/f'{key}-crossnet-choices.csv',index=False)
    save(ROOT/f'{key}-crossnet.npz',**pred)
    table = metrics(np.stack(list(pred.values())),y,key)
    table.insert(0,'method',list(pred))
    table.to_csv(ROOT/f'{key}-crossnet.csv',index=False)
    columns = ['method','o_mae','s_mae','o_rho','s_rho']
    if key=='weight':
        columns += ['o_correct','s_correct','o_light','s_light','o_false_light','s_false_light']
    print(table[table.method.str.endswith('_25')][columns].round(3).to_string(index=False),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--targets',nargs='+',default=['weight','impression','breath','size','contact'],choices=TARGETS)
    parser.add_argument('--limit',type=int)
    args = parser.parse_args()
    device = setup()
    print(device,'five neural models, all training and test treatments',flush=True)
    for key in args.targets:
        experiment(key,device,args.limit)
        if not args.limit:
            report(key)
