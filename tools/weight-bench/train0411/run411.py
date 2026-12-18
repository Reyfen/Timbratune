"""Reproduce the local 0.4.11 study. No downloads, recording or playback."""
from argparse import ArgumentParser
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0,str(BENCH/'train046'))
from pipeline46 import environment

CACHE = ['blind411 draw','whole411','rubber411','paths411']
ANALYZE = ['blind411 score','acoustic411','choose411','delta411','external411','absolute411',
           'cue411','audit411','frames411','support411','replay411']
REPORT = ['report411','verify411']


def main():
    parser = ArgumentParser()
    parser.add_argument('stage',choices=['all','analyze','report','check','compare'])
    parser.add_argument('files',nargs='*',type=Path)
    args = parser.parse_args()
    if len(args.files)!=(2 if args.stage=='compare' else 0):
        parser.error('Only compare accepts recordings. Supply the earlier file then the later file.')
    env = environment()
    extra = ['train0411','train0410','validate049','train049','train048','train047/study','train047']
    env['PYTHONPATH'] = os.pathsep.join([*[str(BENCH/k) for k in extra],env['PYTHONPATH']])
    if args.stage=='compare':
        subprocess.run([sys.executable,'-B',str(HERE/'compare411.py'),*[str(p.resolve()) for p in args.files]],
                       cwd=BENCH,env=env,check=True)
        return
    stages = {'all':CACHE+ANALYZE+REPORT,'analyze':ANALYZE+REPORT,
              'report':REPORT,'check':['verify411']}
    for spec in stages[args.stage]:
        name,*params = spec.split()
        print('Running',spec,flush=True)
        subprocess.run([sys.executable,'-B',str(HERE/(name+'.py')),*params],cwd=BENCH,env=env,check=True)
    subprocess.run(['node',str(HERE/'check411.js')],cwd=BENCH,env=env,check=True)


if __name__=='__main__':
    main()
