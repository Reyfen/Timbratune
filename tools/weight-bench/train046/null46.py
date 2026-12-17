"""What can selecting the best of 288 treatments buy with randomly reassigned votes?"""
import numpy as np
import pandas as pd
from grid import inputs,folds,ROOT,BANDS
from classical import masks,pack


def balanced(preds,truth):
    # Every permutation preserves the listener histogram across the whole corpus.
    hit = np.digitize(preds,BANDS)==truth[None,:,:,None]
    return np.mean([(hit*(truth==k)[None,:,:,None]).sum((2,3))/
                    (2*(truth==k).sum(1)[None]) for k in range(3)],axis=0)


def study(x,y,group,runs):
    rng = np.random.default_rng(46101)
    labels = np.stack([y,*[rng.permutation(y) for _ in range(runs)]])
    truth = np.digitize(labels,BANDS)
    Y = labels.repeat(2,axis=1).T
    train = masks(group.repeat(2))
    predictions = np.empty((x.shape[2],6,len(labels),len(y),2),dtype=np.float32)
    for i in range(x.shape[2]):
        u = x[:,:,i].reshape(len(y)*2,-1).astype(float)
        for j,t in enumerate(train):
            z = ((u-u[t].mean(0))/u[t].std(0).clip(.0001)).clip(-4,4)
            mean = Y[t].mean(0)
            coef = np.linalg.solve(z[t].T@z[t]+t.sum()*np.eye(z.shape[1]),z[t].T@(Y[t]-mean))
            p = (z@coef+mean).T.reshape(len(labels),-1,2)
            missing = np.flatnonzero([not t[::2][group==k][0] for k in range(5)])
            if len(missing)==1:
                predictions[i,0][:,group==missing[0]] = p[:,group==missing[0]]
            else:
                a,b = missing
                predictions[i,a+1][:,group==b] = p[:,group==b]
                predictions[i,b+1][:,group==a] = p[:,group==a]
    all_scores = balanced(predictions[:,0],truth)
    nested = np.empty((runs+1,len(y),2))
    for k in range(5):
        tr,te = group!=k,group==k
        assert all(np.all((truth[:,tr]==j).sum(1)>0) for j in range(3))
        selection = balanced(predictions[:,1+k][:,:,tr],truth[:,tr]).argmax(0)
        nested[:,te] = predictions[selection,0,np.arange(len(labels))][:,te]
    return pd.DataFrame(dict(selection_on_test=all_scores.max(0),
                             honest=balanced(nested[None],truth)[0],fixed=all_scores[0]))


if __name__=='__main__':
    x,y = inputs('weight')
    table = study(x,y,folds('weight'),100)
    table.to_csv(ROOT/'negative-control.csv',index=False)
    print('Real labels',table.iloc[0].round(4).to_dict())
    print('Reassigned',table.iloc[1:].describe().round(4))
