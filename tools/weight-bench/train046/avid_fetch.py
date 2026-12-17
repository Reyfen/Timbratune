import hashlib
import argparse
import requests,time
from grid import ROOT

NAME = 'AVID.zip'
SIZE = 9947986886
MD5 = 'f103fe9592dc78a58915e72b84c08f79'
BASE = 'https://zenodo.org/records/10524873/files/AVID.zip'
DIR = ROOT/'avid'


def download(DIR=DIR,NAME=NAME,SIZE=SIZE,MD5=MD5,BASE=BASE):
    import shutil
    DIR.mkdir(exist_ok=True,parents=True)
    part = DIR/(NAME+'.part')
    final = DIR/NAME
    if final.exists():
        assert final.stat().st_size==SIZE
        return
    if shutil.disk_usage(DIR).free < SIZE+10*1024**3:
        raise IOError('Low disk space')
    start = time.monotonic()
    with requests.Session() as session:
        for attempt in range(10):
            offset = part.stat().st_size if part.exists() else 0
            if offset==SIZE:
                break
            print('Reading bytes from',offset,flush=True)
            try:
                with session.get(BASE,headers={'Range':f'bytes={offset}-{SIZE-1}'},
                                 stream=True,timeout=100) as response:
                    response.raise_for_status()
                    if response.headers.get('Content-Range')!=f'bytes {offset}-{SIZE-1}/{SIZE}':
                        raise ValueError('Range mismatch')
                    with part.open('ab') as out:
                        for chunk in response.iter_content(chunk_size=1024**2):
                            out.write(chunk)
                            if out.tell()//1024**2%128==0:
                                print(out.tell(),round(time.monotonic()-start,1),flush=True)
            except requests.RequestException as e:
                print(type(e).__name__,flush=True)
                time.sleep(20*(1+attempt))
    assert part.stat().st_size==SIZE
    with part.open('rb') as src:
        assert hashlib.file_digest(src,'md5').hexdigest()==MD5
    part.replace(final)
    print('Verified',SIZE,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--vocalset',action='store_true')
    group.add_argument('--microphones',action='store_true')
    args = parser.parse_args()
    if args.microphones:
        download(ROOT,'Microphone_Impulse_Responses.zip',1485159533,
                 'c66c4f46be850aa25022145431b93caa',
                 'https://zenodo.org/records/4633508/files/Microphone_Impulse_Responses.zip')
    elif args.vocalset:
        download(ROOT/'vocalset','VocalSet11.zip',2077243579,
                 '0c09396242f946e7111ad7d8fc649b81',
                 'https://zenodo.org/records/1203819/files/VocalSet11.zip')
    else:
        download()
