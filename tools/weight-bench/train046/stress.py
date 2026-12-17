"""Report sensitivities after transfer. No synthetic speech contributes a perceptual label."""
import argparse
import numpy as np
import pandas as pd
from portable import predict
from grid import ROOT, TARGETS, inputs, BANDS, save, definition
from challenge import BASE,FACTORS,design,CASES
from asymmetric import coefficients


def read(key,mode):
    rows = []
    for person in range(71,108):
        with np.load(ROOT/mode/f'{person}.npz') as raw:
            expected = CASES if mode=='controls' else design(person)
            np.testing.assert_array_equal(raw['cases'],expected)
            rows.append(raw[key])
    return np.vstack(rows)


def analytical(xtra):
    x,y = inputs('weight')
    tr = np.ones(2*len(y),bool)
    weights = np.array([coefficients(x[:,:,i].reshape(len(tr),-1).astype(float),y.repeat(2),tr)
                        for i in range(x.shape[2])])
    p = np.einsum('nid,id->ni',xtra,weights[:,:-1])+weights[:,-1]
    result = []
    for i,score in enumerate(p.T):
        z = score.reshape(37,len(CASES))
        r = {'config':i,'spread':z[:,0].std()}
        for j,name in enumerate(CASES[1:],1):
            b = z[:,5 if j in [6,7] else 0]
            r[name] = np.median(abs(z[:,j]-b))
            r[name+'_flips'] = (np.digitize(z[:,j],BANDS)!=np.digitize(b,BANDS)).sum()
        result.append(r)
    pd.DataFrame(result).merge(definition('weight'),on='config').to_csv(ROOT/'stress-grid.csv',index=False)


def controls():
    rows = []
    predictions = {}
    for key in TARGETS:
        x = read(key,'controls')
        if key=='weight':
            analytical(x)
        for method,value in predict(key,x).items():
            v = value.reshape(37,len(CASES))
            predictions[key+'_'+method] = v
            record = dict(target=key,method=method,spread=v[:,0].std())
            for j,name in enumerate(CASES[1:],1):
                ref = 5 if name in ['high','low'] else 0
                gap = v[:,j]-v[:,ref]
                record[name+'_delta'] = np.median(abs(gap))
                if key=='weight':
                    zones = np.digitize(v,BANDS)
                    record[name] = (zones[:,j]!=zones[:,ref]).sum()
            rows.append(record)
    save(ROOT/'stress.npz',**predictions)
    table = pd.DataFrame(rows)
    table.to_csv(ROOT/'stress.csv',index=False)
    print(table.query("target=='weight'").round(3).to_string(index=False))


def mixed():
    x = read('weight','mixed')
    n = len(design(71))
    fixed = n-40
    assert fixed==1+sum(len(axis)-1 for axis in FACTORS)
    print('Matched source and channel mixtures',n*37)
    rows = []
    results = {}
    for name,p in predict('weight',x).items():
        v = p.reshape(37,n)
        results[name] = v
        def add(factor,setting,after,before):
            gap = after-before
            flip = np.digitize(after,BANDS)!=np.digitize(before,BANDS)
            rows.append(dict(method=name,factor=factor,level=setting,n=gap.size,
                             median=np.median(abs(gap)),p90=np.quantile(abs(gap),.90),
                             flips=flip.sum(),up=(gap>0).sum()))
        j = 1
        for label,axis,anchor in zip(['pitch','resonance','tilt','mic','near','snr','room','compression'],
                                      FACTORS,BASE):
            for level in axis:
                if level==anchor:
                    continue
                add(label,level,v[:,j],v[:,0])
                j += 1
        assert j==fixed
        add('paired_channel',None,v[:,j+1::2],v[:,j::2])
    save(ROOT/'mixed.npz',**results)
    table = pd.DataFrame(rows)
    table.to_csv(ROOT/'mixed.csv',index=False)
    print(table.query("factor=='paired_channel'").round(3).to_string(index=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--mixed',action='store_true')
    if parser.parse_args().mixed:
        mixed()
    else:
        controls()
