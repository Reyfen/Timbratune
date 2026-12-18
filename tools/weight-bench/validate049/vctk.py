"""Sample VCTK without using any listener scores or algorithm outputs."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from pathlib import Path
import re
import threading
import soundfile as sf
from archive import directory,CACHE,SIZE

FIXTURES = {'p294','p339','p311','p345'}
SENTENCES = ['023','021','019','008','003','011']
LOCAL = threading.local()


def selected():
    with directory() as z:
        records = z.infolist()
        offsets = sorted(r.header_offset for r in records)+[z.start_dir]
        end = dict(zip(offsets,offsets[1:]))
        groups = {}
        for r in records:
            m = re.fullmatch(r'wav48_silence_trimmed/(p[0-9]+|s5)/\1_([0-9]+)_mic([12])\.flac',r.filename)
            if not m or m[1] in FIXTURES:
                continue
            groups.setdefault(m[1],{})[m[2],m[3]] = r
        for name,group in sorted(groups.items()):
            biggest = max((n for n,mic in group if mic=='1'),key=lambda n:group[n,'1'].file_size)
            for n in dict.fromkeys([biggest,*SENTENCES]):
                for mic in ['1','2']:
                    if (n,mic) in group:
                        r = group[n,mic]
                        yield r,end[r.header_offset]


def get(job):
    item,end = job
    path = CACHE/Path(item.filename).name
    if not path.exists():
        z = LOCAL.zip
        z.fp.fill(item.header_offset,end)
        data = z.read(item)
        assert len(data)==item.file_size
        tmp = path.with_suffix('.partial')
        tmp.write_bytes(data)
        tmp.replace(path)
    info = sf.info(str(path))
    assert info.channels==1 and info.samplerate==48000
    return info.duration


def init():
    # Separate ZIP handles keep the range buffers independent.
    LOCAL.zip = directory()


if __name__=='__main__':
    jobs = list(selected())
    jobs.sort(key=lambda t:(SENTENCES.index(Path(t[0].filename).name.split('_')[1])
                            if Path(t[0].filename).name.split('_')[1] in SENTENCES else -1,
                            t[0].filename[-6:],t[0].filename))
    print(len(jobs),round(sum(end-i.header_offset for i,end in jobs)/1e6,1),'MB',flush=True)
    t = monotonic()
    with ThreadPoolExecutor(5,initializer=init) as pool:
        count = 0
        for j,duration in enumerate(pool.map(get,jobs),1):
            count += duration>10
            if j%50==0 or j==len(jobs):
                print(j,count,round(monotonic()-t,1),flush=True)
