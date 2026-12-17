"""Private 12-second and 24-second TT windows. Separate replay of each engine."""
from pathlib import Path
import sys
import time
import subprocess
from tempfile import TemporaryDirectory
import os

import numpy as np
import pandas as pd
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import controls as common
from represent import load, encode, ROOT, resample, OUT, TT, DEVICES

WINDOWS = [(0, 12), (12, 24), (24, 36), (0, 24)]
DEST = ROOT / 'sections'


def main():
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(2)
    if device == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.23)
    net = load(device)
    reg = common.session()
    DEST.mkdir(exist_ok=True, parents=True)
    start = time.monotonic()
    for i, take in enumerate(TT):
        with TemporaryDirectory(dir=DEST) as tmp:
            tmp = Path(tmp)
            for j, mic in enumerate(DEVICES):
                x = np.memmap(OUT / 'inputs' / f'{take}_{mic}.pcm', '<f8', 'r')
                onset = int(np.argmax(abs(x) > .08*abs(x).max()))
                onset = min(onset, len(x)-36*44100)
                assert onset >= 0
                for w, (a, b) in enumerate(WINDOWS):
                    key = f'{i}_{j}_{w}'
                    if (DEST / (key+'.npz')).exists():
                        continue
                    part = x[onset+a*44100:onset+b*44100]
                    assert len(part) == (b-a)*44100
                    part.tofile(tmp / (key+'.pcm'))
            for version in ('032', '040'):
                dll = OUT / version / 'probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll'
                (tmp / version).mkdir()
                subprocess.run(['dotnet', str(dll), str(tmp), str(tmp / version)], cwd=dll.parent, check=True)
            common.prepare.DEST = tmp
            for file in sorted(tmp.glob('*.pcm')):
                key = file.stem
                rows = pd.read_csv(tmp / '040' / (key+'.csv'))
                old = pd.read_csv(tmp / '032' / (key+'.csv'))
                x = np.fromfile(file, dtype='<f8')
                y = resample(x, 44100)
                common.prepare.feature(key, x, common.extract(y, reg), rows)
                h = encode(net, y, device)
                with np.load(tmp / (key+'.npz')) as feats:
                    np.savez(tmp / 'out.npz', **feats, v032=old.legacy.mean(), representation=h)
                os.replace(tmp / 'out.npz', DEST / (key+'.npz'))
        print(i, 'elapsed %.1fs' % (time.monotonic()-start))


if __name__ == '__main__':
    main()
