"""Process long-file batches as the public reader archive becomes available."""
import time
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from score import CACHE,work,score
from freeze import DEST,verify


def run():
    wanted = pd.read_csv(DEST/'readers.csv').query("condition=='long'")
    assert len(wanted)==740
    files = [DEST/f'libri/{key}.flac' for key in wanted.id]
    lock = verify()
    CACHE.mkdir(exist_ok=True,parents=True)
    start = time.monotonic()
    with ProcessPoolExecutor(5) as pool:
        while True:
            missing = [p for p in files if not (CACHE/(p.stem+'.npz')).exists()]
            if not missing:
                break
            if time.monotonic()-start>3600:
                raise TimeoutError('Incomplete public archive')
            batch = [p for p in missing if p.is_file()]
            if len(batch)<40 and len(batch)!=len(missing):
                time.sleep(8)
                continue
            jobs = [pool.submit(work,batch[j:j+10],lock) for j in range(0,len(batch),10)]
            for f in jobs:
                failures = f.result()
                if failures:
                    raise RuntimeError(failures)
            print(len(files)-len(missing)+len(batch),'of',len(files),'complete',flush=True)
    s = score(files,lock)
    assert len(s)==740 and s.speaker.nunique()==740 and (s.seconds>10).all()
    s.to_csv(DEST/'libri-scores.csv',index=False)
    print('Completed frozen replay',len(s))


if __name__=='__main__':
    run()
