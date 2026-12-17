"""Aggregate independent reports and recording-level targets without source names."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from acoustic import OUT
from songs import labels,corpus
from prepare import DEST

KIT=OUT/'kit-build/WeightLab/data'
TT=['owner_high_small_light','owner_high_small_light_breathy','owner_extrahigh_small_light',
    'owner_high_large_light','owner_high_large_heavy','owner_low_small_heavy','cisfem','cismale']
DEVICES=['usb','relay','headset','cam']


def build():
    KIT.mkdir(exist_ok=True,parents=True)
    words=pd.read_csv(OUT/'vi.tsv',sep='\t')
    songs=labels().sort_values(['singer','song'])
    assert len(words)==130 and len(songs)==132
    x032=corpus('032').set_index('rec_id').legacy.to_dict()
    x040=corpus('040').set_index('rec_id').legacy.to_dict()
    for tag,db in [('manual_extra',x032),('manual_040',x040)]:
        db.update(pd.read_csv(OUT/(tag+'.csv')).set_index('rec_id').legacy.to_dict())
    for take in TT:
        for device in DEVICES:
            key=take+'_'+device
            for version,db in [('032',x032),('040',x040)]:
                db[key]=round(pd.read_csv(OUT/version/'rows'/(key+'.csv')).legacy.mean(),6)
    rows=[]
    windows=[]
    def add(key,source,person,fold,take,condition,y,spread):
        f=key+('_medium' if source!=2 and condition else '')
        with np.load(DEST/(f+'.npz'),allow_pickle=False) as data:
            mel,aux,cam,secs,app=(data[k] for k in ['mel','aux','cam','seconds','legacy'])
        if source==2 or condition==0:
            assert abs(float(app)-x040[key])<.01,(key,app,x040[key])
        start=len(windows)
        for i,v in enumerate(aux):
            a=mel[i*96:(i+1)*96]
            assert 0<len(a)<=96
            windows.append((np.pad(a,((0,96-len(a)),(0,0))),len(a),v))
        rows.append((source,person,fold,take,condition,y,spread,float(secs),float(app),
                     x032[key] if source==2 or condition==0 else 0.,start,len(aux),cam))
    rng=np.random.default_rng(411)
    sg=rng.permutation([0,3,1,2,4]*4+[0,3])
    for r in songs.itertuples():
        for path in range(2):
            add(r.rec_id,0,r.singer,sg[r.singer],r.song,path,(r.thick-1)/9,0.)
    assert words.wav_path.map(lambda k:Path(k).stem.split('_')[0]).nunique()==130
    sp=rng.permutation(130)%5
    for i,r in words.iterrows():
        ratings=(7-np.array(r['thick-thin'].split('-'),float))/6
        for path in range(2):
            add(Path(r.wav_path).stem,1,100+i,sp[i],0,path,ratings.mean(),ratings.std())
    for i,take in enumerate(TT):
        for j,mic in enumerate(DEVICES):
            add(take+'_'+mic,2,300+max(i-5,0),-1,i,j,-1,0.)
    keys='source person fold take device y spread seconds v040 v032 first count cam'.split()
    data={k:np.asarray(u,dtype='i4' if k in 'source person fold take device first count'.split() else 'f')
          for k,u in zip(keys,zip(*rows))}
    for k,u in zip(['mel','length','aux'],zip(*windows)):
        data[k]=np.asarray(u,dtype={'mel':'f2','aux':'f','length':'i4'}[k])
    assert len(rows)==556 and all(np.isfinite(v).all() for v in data.values())
    np.savez(KIT/'corpus.npz',**data)
    summary={'schema':1,'records':len(rows),'windows':len(windows),'max_windows':int(data['count'].max()),
             'total_input_hours':float(data['seconds'].sum()/3600),'sources':{}}
    for i,label in enumerate(['songs','speech','TT']):
        sel=(data['source']==i)&((data['device']==0)|(i==2))
        summary['sources'][label]=dict(records=int(sel.sum()),people=len(set(data['person'][sel])),
            duration_range_seconds=np.round(np.percentile(data['seconds'][sel],[0,50,100]),2).tolist(),
            at_least_10s=int((data['seconds'][sel]>=10).sum()),folds=np.bincount(data['fold'][sel]+1).tolist())
    print(summary)
    (KIT/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')


if __name__=='__main__':
    build()
