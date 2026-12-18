"""Reproduce the external checks from the TimbraTune bench root."""
from argparse import ArgumentParser
import os
from pathlib import Path
import subprocess
import sys
from freeze import HERE,BENCH,DEST,verify

sys.path.insert(0,str(BENCH/'train046'))
from pipeline46 import environment


def main():
    parser = ArgumentParser()
    parser.add_argument('mode',choices=['fetch','score','report','check','legacy','rate','pairs','pairs-check'])
    parser.add_argument('files',nargs='*',type=Path)
    parser.add_argument('--workers',default=5,type=int)
    args = parser.parse_args()
    if args.files and args.mode!='rate':
        parser.error('Response files are for rate only')
    verify()
    env = environment()
    env['PYTHONPATH'] = os.pathsep.join([str(HERE),*[str(BENCH/k) for k in [
        'train049','train048','train047/study','train047']],env['PYTHONPATH']])
    def run(script,*args):
        print('Running',script,flush=True)
        subprocess.run([sys.executable,'-B',str(HERE/(script+'.py')),*args],
                       cwd=BENCH,env=env,check=True)
    if args.mode in ['pairs','pairs-check']:
        if args.mode=='pairs':
            for name in ['frames032','disagree049','equalize049','inputs049','hybrid049','expert049',
                         'correct049','adapt049','compare049','direct049','pitch049','center049']:
                run(name)
        for name in ['audit049','dose049','progress049','report_pairs049']:
            run(name)
        subprocess.run(['node',str(HERE/'check_pairs049.js')],cwd=BENCH,env=env,check=True)
        return
    if args.mode=='fetch':
        run('sources049')
        run('archive')
        run('transcripts')
        run('vctk')
        run('readers','manifest')
        run('readers','long')
        return
    if args.mode=='rate':
        run('blind049',*[str(p.resolve()) for p in args.files])
        return
    if args.mode=='legacy':
        run('legacy032')
        return
    if args.mode=='score':
        for name in ['vctk','libri']:
            run('score',name,'--workers',str(args.workers))
        run('external049','vctk','libri')
        run('checks049')
        run('bridge049')
        run('order032')
    if args.mode!='check':
        run('legacy032')
        run('blind049')
        run('report_external')
    run('verify049')
    print(DEST/'index.html')


if __name__=='__main__':
    main()
