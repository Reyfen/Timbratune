"""Verify the repeated text, without including transcripts in the report."""
import hashlib
from pathlib import Path
import re
import pandas as pd
from archive import CACHE,directory,request
from vctk import FIXTURES,SENTENCES
from freeze import DEST


def build():
    blob = CACHE/'transcripts.bin'
    if not blob.exists():
        blob.write_bytes(request(0,4700000))
    with directory() as z:
        z.fp.cache = blob.read_bytes()
        z.fp.lo,z.fp.hi = 0,len(z.fp.cache)
        data = []
        for f in z.infolist():
            if not f.filename.startswith('txt/') or not f.filename.endswith('.txt'):
                continue
            voice,item = Path(f.filename).stem.split('_')
            if item not in SENTENCES or voice in FIXTURES:
                continue
            words = re.sub('[^a-z]','',z.read(f).decode('utf-8-sig',errors='replace').lower())
            data.append((voice,item,hashlib.sha256(words.encode()).hexdigest()))
    df = pd.DataFrame(data,columns=['speaker','sentence','token'])
    df['common'] = df.token.eq(df.groupby('sentence').token.transform(lambda x:x.mode().iloc[0]))
    df.to_csv(DEST/'transcripts.csv',index=False)
    print(df.groupby('sentence').common.agg(['size','sum']))


if __name__=='__main__':
    build()
