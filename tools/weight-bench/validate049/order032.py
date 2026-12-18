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
    jobs = list((DEST/'vctk').glob('*_023_mic*.flac'))+list((DEST/'libri').glob('*.flac'))
    todo = [k for k in jobs if not (TEMP/f'{k.stem}.txt').exists()]
    print('New raw scores',len(todo))
    with ThreadPoolExecutor(4) as pool:
        for i in pool.map(batch,[todo[j:j+16] for j in range(0,len(todo),16)]):
            print(i,end=' ',flush=True)


def summarize():
    rows = []
    microphones = []
    for name in ['vctk','vctk-mic2','libri']:
        corpus = name.split('-')[0]
        x = examples(corpus,verify())['long-mic2' if name=='vctk-mic2' else 'long'].join(votes()).sort_index()
        p = np.array([float((TEMP/f'{k}.txt').read_text()) for k in x.id])
        valid = (p>=0)&(p<20)
        def record(key,i,j):
            hit = direction(p[i]-p[j])
            ok = valid[i]&valid[j]
            v = x.adjusted.to_numpy()
            blend = direction(v[i]-v[j])
            win = ((hit>blend)&ok).sum()
            loss = ((hit<blend)&ok).sum()
            rows.append(dict(corpus=name,comparison=key,n=len(i),valid=int(ok.sum()),
                             legacy_only=win,adjusted_only=loss,adjusted_rate=blend.mean(),
                             correct=hit[ok].sum(),all_raw=hit.mean(),valid_only=hit[ok].mean(),
                             invalid_readings=int((~valid).sum()),including_invalid=hit[ok].sum()/len(i)))
        if corpus=='vctk':
            a = attributes()
            a = a[(a.attr=='Thin')&a.left.isin(x.index)&a.right.isin(x.index)]
            i,j = x.index.get_indexer(a.left),x.index.get_indexer(a.right)
            record('Thin',i,j)
            signals = x[['mean','duration','phase','adjusted']].to_numpy()
            scores = np.c_[signals,p]
            microphones.append(pd.DataFrame(direction(scores[i]-scores[j]),index=a.pair,
                                           columns=['mean','duration','phase','adjusted','raw032']))
            keep = abs(x.st.to_numpy()[i]-x.st.to_numpy()[j])<=2
            record('Thin-near',i[keep],j[keep])
            lower = x.st.to_numpy()[j]-x.st.to_numpy()[i]<-2
            record('Thin-opposed',i[lower],j[lower])
        b = x.bright.to_numpy()
        i,j = np.where(b[None,:]-b[:,None]>=1.)
        keep = abs(x.st.to_numpy()[i]-x.st.to_numpy()[j])<=2
        record('brightness-near',i[keep],j[keep])
        lower = x.st.to_numpy()[j]-x.st.to_numpy()[i]<-2
        record('brightness-opposed',i[lower],j[lower])
    pd.DataFrame(rows).to_csv(DEST/'legacy-order.csv',index=False)
    m1,m2 = microphones
    pd.testing.assert_index_equal(m1.index,m2.index)
    assert m1.isin([0,1]).all().all() and m2.isin([0,1]).all().all()
    pd.DataFrame(dict(first=m1.sum(),second=m2.sum(),flipped=(m1!=m2).sum(),
                      both_correct=(m1*m2).sum(),both_wrong=((1-m1)*(1-m2)).sum())).to_csv(
                          DEST/'paired-microphones.csv',index_label='model')


if __name__=='__main__':
    import sys
    replay()
    if '--partial' not in sys.argv:
        summarize()
