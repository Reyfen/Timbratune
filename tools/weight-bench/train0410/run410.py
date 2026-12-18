"""Tools for the local 0.4.10 study. No audio capture or playback."""
from argparse import ArgumentParser
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0,str(BENCH/'train046'))
from pipeline46 import environment

RUN = ['examples410','anchor410','nuisance410','screen410','protect410','pitch410','long410']
CHECK = ['transfer410','relative410','change410','match410','audit410','stress410','confidence410','report410','verify410']


def main():
    parser = ArgumentParser()
    parser.add_argument('stage',choices=['fetch','all','check','report','compare'])
    parser.add_argument('files',nargs='*',type=Path)
    args = parser.parse_args()
    if args.stage=='compare' and len(args.files)!=2:
        parser.error('Supply two recordings from one person, earlier then later')
    if args.files and args.stage!='compare':
        parser.error('Only compare accepts audio files')
    env = environment()
    extra = ['train0410','validate049','train049','train048','train047/study','train047']
    env['PYTHONPATH'] = os.pathsep.join([*[str(BENCH/k) for k in extra],env['PYTHONPATH']])
    stages = {'fetch':['fetch410'],'all':RUN+CHECK,'check':CHECK,'report':CHECK[-2:],'compare':['compare410']}
    for name in stages[args.stage]:
        print('Running',name,flush=True)
        subprocess.run([sys.executable,'-B',str(HERE/(name+'.py')),*[str(p.resolve()) for p in args.files]],
                       cwd=BENCH,env=env,check=True)


if __name__=='__main__':
    main()
