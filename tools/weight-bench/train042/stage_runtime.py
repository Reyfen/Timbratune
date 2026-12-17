"""Stage the pinned win_amd64 runtime. No installation or PATH changes on target."""
from pathlib import Path
import shutil
import zipfile
import hashlib
import sys
import os

ROOT=Path(__file__).resolve().parents[1]/'obj/kit-build'
DEST=ROOT/'WeightLab/runtime'
VC=Path(os.environ.get("TT_CRT",r"C:\Program Files\Microsoft Visual Studio\18\Community\VC\Redist\MSVC\14.51.36231\x64\Microsoft.VC145.CRT"))


def digest(path):
    with open(path,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def stage():
    DEST.mkdir(exist_ok=True,parents=True)
    python=ROOT/'python-3.11.9-embed-amd64.zip'
    torch=ROOT/'torch-2.7.1+cu118-cp311-cp311-win_amd64.whl'
    assert digest(python)=='009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b'
    assert digest(torch)=='584e5ee99d29286b93be2fba3b3f1f5b9d7a4b9055a288eb31b33100a1f09ed9'
    with zipfile.ZipFile(python) as f:
        f.extractall(DEST)
    assert (VC/'msvcp140.dll').is_file()
    for p in VC.glob('*.dll'):
        shutil.copyfile(p,DEST/p.name)
    (DEST/'python311._pth').write_text('python311.zip\n.\npackages\n../app\n',encoding='ascii')
    archives=[python,*sorted((ROOT/'deps').glob('*.whl')),torch]
    assert len(archives)==11
    for p in archives[1:]:
        print("Unpacking",p.name,flush=True)
        with zipfile.ZipFile(p) as f:
            for info in f.infolist():
                k=info.filename
                if k.startswith('torch/include/') or k.endswith(('.lib','.pdb')):
                    continue
                f.extract(info,DEST/'packages')
    (DEST/'sources.sha256').write_text(''.join(f'{digest(p)}  {p.name}\n' for p in archives),encoding='ascii')


if __name__=='__main__':
    stage()
