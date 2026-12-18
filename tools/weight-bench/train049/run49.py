"""Run 0.4.9 offline tests from the existing listener panel and 0.4.8 archives."""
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
DIR = OBJ/'weight049'


def main():
    parser = ArgumentParser()
    parser.add_argument('--mode',choices=['train','score','report','check'],default='report')
    parser.add_argument('--device',choices=['cuda','cpu'],default='cuda')
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--private',action='store_true',help='Include the local four-microphone checks')
    parser.add_argument('--file',type=Path,help='Compare full-file estimates from a WAV')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--reference',type=Path,help='Another natural speech recording from the same input')
    group.add_argument('--skip',action='store_true',help='Use no voice profile, the offline default')
    parser.add_argument('--windows',action='store_true',help='Also measure overlapping windows')
    args = parser.parse_args()
    if not args.file and (args.reference or args.skip or args.windows):
        parser.error('Choose an input with --file for WAV options')
    env = environment()
    env['PYTHONPATH'] = os.pathsep.join([str(HERE),str(BENCH/'train048'),str(BENCH/'train047/study'),
                                        str(BENCH/'train047'),env['PYTHONPATH']])
    def run(script,*extra):
        print('Running',script,flush=True)
        subprocess.run([sys.executable,'-B',str(HERE/(script+'49.py')),*extra],cwd=BENCH,env=env,check=True)
    if args.file:
        cmd = [str(args.file.resolve())]
        if args.reference:
            cmd.extend(['--reference',str(args.reference.resolve())])
        if args.windows:
            cmd.append('--windows')
        run('replay',*cmd)
        return
    def guard():
        return [hashlib.sha256((OBJ/key).read_bytes()).digest() for key in
                ['vi.tsv','weight047/base.npz','weight047/panel/folds.npz','weight048/stack.npz']]
    before = guard()
    try:
        extra = ['--private'] if args.private else []
        corpora = ['rated','ears']+(['tt'] if args.private else [])
        workers = ['--workers',str(args.workers)]
        if args.mode=='train':
            run('fit','--device',args.device)
            run('frames',*corpora,*workers)
            run('calfiles',*workers)
            run('pulse','teacher',*corpora,*workers)
            run('edits',*workers)
            run('synthetic')
            if args.private:
                run('short')
        if args.mode in ['train','score']:
            run('time',*corpora)
            for script in ['profile','evidence','phase','bias','combined','audit','direction']:
                run(script,*extra)
        if args.mode!='check':
            run('report',*extra)
        run('verify',*extra)
    finally:
        if before!=guard():
            raise RuntimeError('A source vote or earlier reference changed')
    print(DIR/'index.html')


if __name__=='__main__':
    main()
