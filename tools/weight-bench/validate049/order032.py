"""Additional raw rank comparator. Does not use any of the display conversions."""
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd
import soundfile as sf
from freeze import DEST,OUT,verify
from acoustic import resample
from external049 import attributes,votes,direction,examples

TEMP = DEST/'legacy'
DLL = OUT/'032/probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll'


def batch(items):
    with TemporaryDirectory(dir=TEMP) as root:
        path = Path(root)
        (path/'out').mkdir()
        for i,k in enumerate(items):
            x,sr = sf.read(k)
            resample(x,sr,44100).astype('<f8').tofile(path/f'u{i}.pcm')
        subprocess.run(['dotnet',str(DLL),str(path),str(path/'out')],cwd=DLL.parent,check=True)
        for i,k in enumerate(items):
            raw = pd.read_csv(path/'out'/f'u{i}.csv').legacy.mean()
            assert np.isfinite(raw)
            (TEMP/f'{k.stem}.txt').write_text(str(raw),encoding='utf-8')
    return len(items)


def replay():
    verify()
    TEMP.mkdir(exist_ok=True,parents=True)
    jobs = list((DEST/'vctk').glob('*_023_mic1.flac'))+list((DEST/'libri').glob('*.flac'))
    todo = [k for k in jobs if not (TEMP/f'{k.stem}.txt').exists()]
    print('New raw scores',len(todo))
    with ThreadPoolExecutor(4) as pool:
        for i in pool.map(batch,[todo[j:j+16] for j in range(0,len(todo),16)]):
            print(i,end=' ',flush=True)


def summarize():
    rows = []
    for corpus in ['vctk','libri']:
        x = examples(corpus,verify())['long'].join(votes()).sort_index()
        p = np.array([float((TEMP/f'{k}.txt').read_text()) for k in x.id])
        valid = (p>=0)&(p<20)
        def record(key,i,j):
            hit = direction(p[i]-p[j])
            ok = valid[i]&valid[j]
            rows.append(dict(corpus=corpus,comparison=key,n=len(i),valid=int(ok.sum()),
                             correct=hit[ok].sum(),all_raw=hit.mean(),valid_only=hit[ok].mean(),
                             invalid_readings=int((~valid).sum()),including_invalid=hit[ok].sum()/len(i)))
        if corpus=='vctk':
            a = attributes()
            a = a[(a.attr=='Thin')&a.left.isin(x.index)&a.right.isin(x.index)]
            i,j = x.index.get_indexer(a.left),x.index.get_indexer(a.right)
            record('Thin',i,j)
            keep = abs(x.st.to_numpy()[i]-x.st.to_numpy()[j])<=2
            record('Thin-near',i[keep],j[keep])
        b = x.bright.to_numpy()
        i,j = np.where(b[None,:]-b[:,None]>=1.)
        keep = abs(x.st.to_numpy()[i]-x.st.to_numpy()[j])<=2
        record('brightness-near',i[keep],j[keep])
    pd.DataFrame(rows).to_csv(DEST/'legacy-order.csv',index=False)


if __name__=='__main__':
    import sys
    replay()
    if '--partial' not in sys.argv:
        summarize()
