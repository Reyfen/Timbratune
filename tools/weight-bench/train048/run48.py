"""Reproduce the offline selector comparison and replay on complete WAV files."""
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
DIR = OBJ/'weight048'


def main():
    parser = ArgumentParser()
    parser.add_argument('--mode',choices=['train','gates','score','report','check'],default='report')
    parser.add_argument('--device',choices=['cuda','cpu'],default='cuda')
    parser.add_argument('--file',type=Path)
    parser.add_argument('--private',action='store_true',help='Include local TT captures in transfer checks')
    args = parser.parse_args()
    env = environment()
    env['PYTHONPATH'] = os.pathsep.join([str(HERE),str(BENCH/'train047/study'),str(BENCH/'train047'),
                                        env['PYTHONPATH']])
    def run(script,*extra):
        print('Running',script,*extra,flush=True)
        subprocess.run([sys.executable,'-B',str(HERE/(script+'48.py')),*extra],cwd=BENCH,env=env,check=True)
    if args.file:
        run('replay',str(args.file.resolve()))
        return
    def guard():
        return [hashlib.sha256((OBJ/key).read_bytes()).digest() for key in
                ['vi.tsv','weight047/base.npz','weight047/panel/folds.npz','weight047/panel/cross.json']]
    before = guard()
    try:
        extra = ['--private'] if args.private else []
        if args.mode=='train':
            run('inner','routes')
            run('inner','k')
            run('inner','n','--device',args.device)
            run('stack')
        if args.mode in ['train','gates']:
            run('train','--device',args.device)
        if args.mode in ['train','gates','score']:
            run('extra','ears')
            run('matched','bookends')
            if args.private:
                run('private')
                run('train','--local-only')
                run('extra','windows')
                run('matched','matched')
        if args.mode!='check':
            run('assess',*extra)
            run('report',*extra)
        run('verify',*extra)
    finally:
        if before!=guard():
            raise RuntimeError('A source vote or earlier reference changed')
    print(DIR/'index.html')


if __name__=='__main__':
    main()
