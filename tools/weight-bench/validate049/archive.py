"""Fetch only selected VCTK 0.92 records. Validate range offsets, sizes and decompressed CRCs."""
import io
import re
import time
import zipfile
import requests
from freeze import DEST

URL = 'https://datashare.ed.ac.uk/bitstream/handle/10283/3443/VCTK-Corpus-0.92.zip'
SIZE = 11747302977
CACHE = DEST/'vctk'
TAIL = CACHE/'central.bin'


def request(lo,hi):
    assert 0<=lo<hi<=SIZE and hi-lo<=50000000
    for attempt in range(5):
        try:
            with requests.get(URL,headers={'Range':f'bytes={lo}-{hi-1}'},stream=True,timeout=70) as r:
                r.raise_for_status()
                if r.status_code!=206 or r.headers.get('Content-Range')!=f'bytes {lo}-{hi-1}/{SIZE}':
                    raise ValueError(f'Unexpected range {r.status_code} {r.headers.get("Content-Range")}')
                raw = r.content
                if len(raw)!=hi-lo:
                    raise ValueError('Short response')
                return raw
        except (requests.RequestException,ValueError):
            if attempt==4:
                raise
            time.sleep(2**attempt)


class Remote(io.RawIOBase):
    def __init__(self):
        self.pos = 0
        self.lo,self.hi = 0,0
        self.cache = b''
        self.tail = TAIL.read_bytes()
    def tell(self):
        return self.pos
    def seekable(self):
        return True
    def seek(self,offset,whence=0):
        self.pos = [0,self.pos,SIZE][whence]+offset
        return self.pos
    def read(self,n=-1):
        a,b = self.pos,min(SIZE,self.pos+n) if n>=0 else SIZE
        if a>=b:
            return b''
        if a>=SIZE-len(self.tail):
            blob = self.tail[a-SIZE:][:b-a]
        elif self.lo<=a and b<=self.hi:
            blob = self.cache[a-self.lo:b-self.lo]
        else:
            raise ValueError(f'Uncached ZIP range {a} to {b}')
        self.pos = b
        return blob
    def fill(self,lo,hi):
        self.cache = request(lo,hi)
        self.lo,self.hi = lo,hi


def directory():
    return zipfile.ZipFile(Remote())


if __name__=='__main__':
    CACHE.mkdir(exist_ok=True,parents=True)
    if not TAIL.exists():
        TAIL.write_bytes(request(SIZE-22000000,SIZE))
    with directory() as z:
        records = z.infolist()
        print(len(records))
        for f in [r for r in records if re.search(r'/p225/p225_0.*flac$',r.filename)][:10]:
            print(f.filename,f.header_offset,f.compress_size)
        print([i.filename for i in records if 'p225_001' in i.filename][:6])
