"""Generate a local, model-blind 48-recording test, with four hidden repetitions."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd
import soundfile as sf
from external049 import votes
from freeze import KEYS,DEST,verify,digest

HERE = Path(__file__).resolve().parent
SEED = 490612


def sample():
    # The proxy enriches the sample for lighter voices. Never read a model output to select a clip.
    rng = np.random.default_rng(SEED)
    eligible = pd.read_csv(DEST/'readers.csv',dtype={'speaker_id':str}).query('condition=="long"')
    libri = eligible.set_index('speaker_id')['id']
    vctk = pd.Series({p.stem.split('_')[0]:p.stem for p in sorted((DEST/'vctk').glob('*_023_mic1.flac'))
                      if sf.info(str(p)).duration>10})
    selected = []
    for corpus,ids,n in [('libri',libri,32),('vctk',vctk,16)]:
        bright = votes().loc[ids.index].bright
        for pool,size in [(bright>=4.5,n//2),((bright<4.5)&(bright>2.5),n//4),(bright<=2.5,n//4)]:
            keys = rng.choice(sorted(ids.index[pool]),size=size,replace=False)
            selected.extend((corpus,ids[k]) for k in keys)
    rng.shuffle(selected)
    assert len({key.split('_')[0] for _,key in selected})==48
    return selected


def make():
    data = []
    for corpus,name in sample():
        path = DEST/corpus/(name+'.flac')
        assert sf.info(str(path)).duration>10
        data.append(dict(key=digest(path)[:16],id=name,corpus=corpus))
    token = hashlib.sha256(json.dumps(data).encode()).hexdigest()[:16]
    assert len({row['key'] for row in data})==48
    return token,data


def build():
    token,items = make()
    audio = {}
    for item in items:
        path = DEST/item['corpus']/(item['id']+'.flac')
        audio[item['key']] = base64.b64encode(path.read_bytes()).decode('ascii')
    page = (HERE/'listen.html').read_text(encoding='utf-8')
    page = page.replace('STUDY_TOKEN',token).replace('/* AUDIO */{}',json.dumps(audio))
    (DEST/'listen.html').write_text(page,encoding='utf-8')
    print('Blind panel',token,len(audio),'recordings')


def parse(reply,token,keys):
    if reply.get('panel')!=token or not reply.get('session'):
        raise ValueError('Unrecognized listener file')
    records = reply['answers']
    if not 1<=len(records)<=52:
        raise ValueError('No ratings or too many records')
    seen = {}
    for item in records:
        k,v = item['key'],item['value']
        if k not in keys or (v is not None and (type(v) not in [int,float] or not 1<=v<=7)):
            raise ValueError('Invalid sample or rating')
        seen.setdefault(k,[]).append(v)
    if max(map(len,seen.values()))>2 or sum(len(a)>1 for a in seen.values())>4:
        raise ValueError('Unexpected repeats')
    valid = {k:[v for v in values if v is not None] for k,values in seen.items()}
    repeated = [abs(v[0]-v[1]) for v in valid.values() if len(v)==2]
    return {k:np.mean(v) for k,v in valid.items() if v},repeated


def analyze(files):
    lock = verify()
    token,items = make()
    keys = [v['key'] for v in items]
    people = {}
    repeats = []
    for path in files:
        reply = json.loads(path.read_text(encoding='utf-8'))
        ratings,gaps = parse(reply,token,keys)
        if reply['session'] in people:
            raise ValueError('Duplicate session. Include only the latest export from each listener.')
        people[reply['session']] = ratings
        repeats.extend(gaps)
    frame = pd.DataFrame(people,index=keys)
    scores = pd.concat([pd.read_csv(DEST/(k+'-scores.csv')) for k in ['vctk','libri']]).set_index('id')
    assert scores.lock.eq(lock).all()
    z = scores.loc[[q['id'] for q in items]].copy()
    z['listeners'] = frame.count(axis=1).to_numpy()
    z['rating'] = frame.mean(axis=1).to_numpy()
    print('Sessions',len(people),'Median absolute gap on repeats',np.median(repeats) if repeats else 'unavailable')
    ready = z[z.listeners>=3]
    if ready.empty:
        print('No clip has three different listener sessions yet.')
        return
    print(len(ready),'of 48 recordings with at least three listener sessions')
    rows = []
    for name,q in [('all',ready),('light',ready[ready.rating<3.4]),('other',ready[ready.rating>=3.4])]:
        if not len(q):
            continue
        for k in KEYS:
            e = q[k]-q.rating
            rows.append(dict(group=name,model=k,n=len(q),mae=abs(e).mean(),bias=e.mean(),
                             large=(abs(e)>1).sum()))
    result = pd.DataFrame(rows)
    print(result.round(4).to_string(index=False))
    result.to_csv(DEST/'direct-ratings.csv',index=False)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('files',nargs='*',type=Path)
    args = parser.parse_args()
    if args.files:
        analyze(args.files)
    else:
        build()
