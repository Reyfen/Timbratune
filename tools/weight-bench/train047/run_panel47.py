"""Repeat the 0.4.7 panel using the existing local bench caches and pinned offline environment."""
from argparse import ArgumentParser
import hashlib
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0,str(BENCH/'train046'))
from pipeline46 import environment

OBJ = BENCH/'obj'
OUT = OBJ/'weight047/panel'


def main():
    parser = ArgumentParser()
    parser.add_argument('--mode',choices=['train','evaluate','report','check'],default='report')
    parser.add_argument('--device',choices=['cpu','cuda'],default='cuda')
    parser.add_argument('--file',type=Path)
    parser.add_argument('--models',nargs='+')
    opts = parser.parse_args()
    env = environment()
    env['PYTHONPATH'] = os.pathsep.join([str(HERE/'study'),str(HERE),env['PYTHONPATH']])
    def call(script,*args):
        print('Running',script,flush=True)
        subprocess.run([sys.executable,'-B',str(HERE/(script+'47.py')),*args],env=env,cwd=BENCH,check=True)
    if opts.file:
        call('replay',str(opts.file.resolve()),*(['--models',*opts.models] if opts.models else []))
        return
    def snapshot():
        return [hashlib.sha256((OBJ/x).read_bytes()).digest() for x in
                ['vi.tsv','weight047/base.npz','weight046/light-study/readings.csv']]
    before = snapshot()
    OUT.mkdir(exist_ok=True,parents=True)
    try:
        if opts.mode=='train':
            call('angle')
            call('panel')
            call('refit')
            for kind in ['k','n']:
                call('sweep',kind,'--device',opts.device)
        if opts.mode in ['train','evaluate']:
            call('evaluate')
            call('cross')
        if opts.mode!='check':
            call('results')
        call('audit')
        call('replay')
    finally:
        if before!=snapshot():
            raise RuntimeError('A source vote or frozen estimate file changed')
    print(OUT/'index.html')


if __name__=='__main__':
    main()
