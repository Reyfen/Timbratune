"""Reproduce the measurement report from existing local audio, spectra and frozen predictions."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
sys.path.insert(0,str(BENCH/'train046'))
from pipeline46 import environment

OBJ = BENCH/'obj'
RESULTS = OBJ/'weight047/study'
STEPS = ['dense47','cohorts47','contrasts47','channels47','ratings47','split47','spectra47','anatomy47',
         'twins47','within47','order47','ranking47','resonance47','reference47','cycles47','plates47','report47','verify47']
FROZEN = ['vi.tsv','weight047/base.npz','weight046/light-study/readings.csv',
          'weight046/light-study/trial-scores.npz','weight046/channel-scores.npz','weight046/weight-nested.npz',
          'weight046/measured-scores.npz','weight046/unseen-scores.npz','weight046/angle-scores.npz',
          *[f'weight046/certainty/{i}.npz' for i in range(10)]]


def snapshot():
    return {k:hashlib.sha256((OBJ/k).read_bytes()).hexdigest() for k in FROZEN}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report-only',action='store_true',help='Use saved study measurements and figures')
    args = parser.parse_args()
    state = snapshot()
    if not args.report_only:
        for pattern,count in [('libri/*.wav',130),('weight046/light-study/spectra/*-*.npz',260),
              ('weight046/light-study/atlas/*.png',48),('weight047/source2/[0-9]*.npz',130),
              ('weight046/pulses/avid/*.npz',795),('weight046/pulses/ptdb/*.npz',940)]:
            if len(list(OBJ.glob(pattern)))<count:
                raise RuntimeError(f'Missing local inputs under {pattern}. See the study README.')
    env = environment()
    env['PYTHONPATH'] = os.pathsep.join([str(HERE),str(HERE.parent),env['PYTHONPATH']])
    RESULTS.mkdir(exist_ok=True,parents=True)
    t = time.monotonic()
    try:
        for script in (STEPS[-2:] if args.report_only else STEPS):
            print(f'{time.monotonic()-t:7.1f}s   {script}',flush=True)
            subprocess.run([sys.executable,'-B',str(HERE/(script+'.py'))],env=env,cwd=BENCH,check=True)
    finally:
        if state!=snapshot():
            raise RuntimeError('A source vote or frozen estimate file changed during this study')
    print(f'{time.monotonic()-t:.1f}s   {len(state)} reference files unchanged. Report at {RESULTS/"index.html"}')


if __name__=='__main__':
    main()
