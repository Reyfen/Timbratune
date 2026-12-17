"""Build the portable ZIP with only approved files. Keep private assets under obj/."""
import hashlib
from pathlib import Path
import zipfile
import json
import shutil
import sys
import os

SRC=Path(__file__).resolve().parent
WORK=SRC.parent/'obj'/'kit-build'
HOME=WORK/'WeightLab'
TARGET=WORK/'Timbratune-0.4.2-Training.zip'
RUNTIME=WORK/'runtime.partial.zip'


def checksum(p):
    with open(p,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def include(z,p):
    rel=p.relative_to(HOME)
    assert '..' not in rel.parts and not p.is_symlink()
    z.write(p,'WeightLab/'+rel.as_posix())


def runtime():
    assert (HOME/'runtime/sources.sha256').is_file()
    paths=sorted(p for p in (HOME/'runtime').rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    print('Runtime files',len(paths),flush=True)
    hashes={}
    with zipfile.ZipFile(RUNTIME,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=2) as z:
        for i,p in enumerate(paths):
            include(z,p)
            hashes[p.relative_to(HOME).as_posix()]=checksum(p)
            if i%2000==0:
                print(i,z.fp.tell(),flush=True)
    (WORK/'runtime-hashes.json').write_text(json.dumps(hashes),encoding='utf-8')
    print(RUNTIME.stat().st_size)


def sync():
    (HOME/'app').mkdir(exist_ok=True)
    for f in (SRC/'app').glob('*.py'):
        shutil.copyfile(f,HOME/'app'/f.name)
    for f in SRC.iterdir():
        if f.suffix in ('.md','.json','.cmd','.txt'):
            shutil.copyfile(f,HOME/f.name)


def pack():
    sync()
    files=[*sorted((HOME/'app').glob('*.py')),HOME/'data'/'corpus.npz',HOME/'data'/'summary.json',
           *sorted(HOME.glob('*.cmd')),*sorted(HOME.glob('*.md')),HOME/'plan.json',HOME/'READ-FIRST.txt']
    if (HOME/'RETURN-local.zip').exists():
        files.append(HOME/'RETURN-local.zip')
    integrity=json.loads((WORK/'runtime-hashes.json').read_text())
    for p in files:
        assert p.is_file()
        integrity[p.relative_to(HOME).as_posix()]=checksum(p)
    manifest=HOME/'integrity.json'
    manifest.write_text(json.dumps(integrity,sort_keys=True),encoding='utf-8')
    tmp=WORK/'complete.tmp'
    shutil.copyfile(RUNTIME,tmp)
    with zipfile.ZipFile(tmp,'a',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for f in [*files,manifest]:
            include(z,f)
        assert len(z.namelist())==len(set(z.namelist()))==len(integrity)+1
        assert not any(name.lower().endswith(('.wav','.pcm','.flac','.mp3')) for name in z.namelist())
        assert not any('\\' in name or '..' in Path(name).parts for name in z.namelist())
        print('Archive entries',len(z.namelist()),'uncompressed bytes',sum(i.file_size for i in z.infolist()))
    os.replace(tmp,TARGET)
    print(TARGET,TARGET.stat().st_size,checksum(TARGET),flush=True)


if __name__=='__main__':
    {'runtime':runtime,'sync':sync,'pack':pack}[sys.argv[1]]()
