"""Sample one long recording per new DreamVoiceDB reader, with verified speaker IDs and durations."""
import argparse
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import io
import threading
import time
from urllib.parse import urlparse
import numpy as np
import pandas as pd
import requests
import soundfile as sf
from freeze import DEST,OUT

SPLIT = 'train.clean.360'
URL = 'https://datasets-server.huggingface.co/rows'
ROOT = DEST/'libri'
LOCAL = threading.local()


def choices():
    import pyarrow.parquet as pq
    old = set(pd.read_csv(OUT/'vi.tsv',sep='\t').wav_path.str.split('/').str[2])
    ids = pd.read_csv(DEST/'dreamvoice.csv',usecols=['speaker_id'],dtype=str).speaker_id
    fresh = set(ids[ids.str.fullmatch('[0-9]+')])-old
    assert len(old)==130 and len(fresh)==749
    df = pq.read_table(OUT/f'{SPLIT}.parquet',columns=['id','phonemes','speaking_rate','speaker_id']).to_pandas()
    df['offset'] = df.index
    df = df[df.speaker_id.isin(fresh)].copy()
    assert df.speaker_id.nunique()==len(fresh)
    assert (df.id.str.split('_').str[0]==df.speaker_id).all()
    df['estimated'] = df.phonemes.str.len()/df.speaking_rate.replace(0,np.nan)
    records = []
    for condition,target,mask in [('long',12,df.estimated>10.01),('short',5,df.estimated.between(3,7))]:
        part = df[mask].copy()
        part['distance'] = abs(part.estimated-target)
        part = part.sort_values(['distance','id']).drop_duplicates('speaker_id')
        part['condition'] = condition
        records.append(part[['id','speaker_id','offset','estimated','condition']].sort_values('offset'))
    return pd.concat(records,ignore_index=True)


def get(url,params=None):
    if not hasattr(LOCAL,'session'):
        LOCAL.session = requests.Session()
    for attempt in range(5):
        try:
            r = LOCAL.session.get(url,params=params,timeout=45)
            if r.status_code==429:
                time.sleep(min(180,max(15,int(r.headers.get('Retry-After','60')))))
                continue
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt==4:
                raise RuntimeError('Audio request failed') from None
            time.sleep(2**attempt)
    raise RuntimeError('Retry limit')


def fetch(row):
    path = ROOT/(row.id+'.flac')
    if not path.exists():
        r = get(URL,dict(dataset='mythicinfinity/libritts_r',config='all',split=SPLIT,
                         offset=int(row.offset),length=1))
        info = r.json()['rows'][0]['row']
        if info['id']!=row.id or str(info['speaker_id'])!=row.speaker_id:
            raise ValueError(f'ID mismatch at offset {row.offset}')
        src = info['audio'][0]['src']
        if urlparse(src).hostname!='datasets-server.huggingface.co' or not src.startswith('https://'):
            raise ValueError('Unexpected public audio source')
        x,fs = sf.read(io.BytesIO(get(src).content))
        if x.ndim!=1 or fs<16000 or abs(len(x)/fs-row.estimated)>.2:
            raise ValueError(f'Audio format or duration mismatch at {row.offset}')
        tmp = path.with_suffix('.partial')
        sf.write(tmp,x,fs,format='FLAC',subtype='PCM_24')
        tmp.replace(path)
    return sf.info(str(path)).duration


def run(condition,limit,workers):
    ROOT.mkdir(exist_ok=True,parents=True)
    data = choices()
    jobs = list(data[data.condition==condition].itertuples())
    print('Available',data.condition.value_counts().to_dict(),flush=True)
    if limit:
        jobs = jobs[:limit]
    start = time.monotonic()
    with ThreadPoolExecutor(workers) as pool:
        pending = [pool.submit(fetch,r) for r in jobs]
        for j,f in enumerate(as_completed(pending),1):
            t = f.result()
            if condition=='long':
                assert t>10
            if j%25==0 or j==len(jobs):
                print(j,len(jobs),round(t,2),round(time.monotonic()-start,1),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('condition',choices=['long','short','manifest'])
    parser.add_argument('--limit',type=int)
    parser.add_argument('--workers',type=int,default=3)
    args = parser.parse_args()
    if args.condition=='manifest':
        data = choices()
        data.to_csv(DEST/'readers.csv',index=False)
        print(data.groupby('condition').estimated.describe())
    else:
        run(args.condition,args.limit,args.workers)
