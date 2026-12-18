"""Pin the external replay and check it before any blind prediction."""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
OUT = BENCH/'obj'
DEST = OUT/'validation049'
LOCK = HERE/'frozen.json'
KEYS = ['mean','duration','phase','adjusted']


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def snapshot():
    panel = OUT/'weight047/panel'
    cross = json.loads((panel/'cross.json').read_text(encoding='utf-8'))
    names = {'k-a-density','n-h-density'}
    for key in ['cross/light-net/5/1','cross/equal/5/1']:
        for left,_,right,_ in cross[key]:
            names.update([left,right])
    files = [panel/'folds.npz',panel/'cross.json',OUT/'camp.onnx',OUT/'vi.tsv']
    files += [OUT/f'weight049/{key}-fit.npz' for key in ['lead','adjusted']]
    files += [panel/f'models/{name}.npz' for name in sorted(names)]
    files += [OUT/k/'probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll' for k in ['032','040']]
    files += [BENCH/(name+'.py') for name in [
        'train049/replay49','train049/combined49','train049/frames49','train049/phase49',
        'train049/pulse49','train049/time49','train048/stack48','train047/replay47','train047/source47',
        'train047/panel47','train047/cross47','train047/kernel47','train047/sweep47','train047/data47',
        'train047/results47','train047/evaluate47','train046/audio46','train046/channels','acoustic']]
    return {f.relative_to(BENCH).as_posix():digest(f) for f in files}


def verify():
    d = json.loads(LOCK.read_text(encoding='utf-8'))
    if snapshot()!=d['sha256'] or d['order']!=KEYS:
        raise RuntimeError('The frozen research model or signal processing changed')
    return digest(LOCK)


if __name__=='__main__':
    import sys
    if '--create' in sys.argv:
        data = snapshot()
        with LOCK.open('x',encoding='utf-8',newline='\n') as f:
            json.dump(dict(commit='87b8dde',order=KEYS,sha256=data),f,indent=2)
            f.write('\n')
    print(verify())
