"""Resume the local 0.4.6 bench from prepared caches. No fetching, playback or publishing."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
ROOT = BENCH/'obj/weight046'
STAGES = {
    'signals': ['audio46'],
    'screen': ['classical','nets','assess','portable','factors','asymmetric','null46','verify46 -v'],
    'crossnet': ['crossnet46'],
    'objectives': ['objectives'],
    'timing': ['temporal'],
    'speech': ['fusion','listeners','confounds','opposed','router','agreement','augment','resynthesis','ranges','sets46'],
    'controls': ['challenge','stress','stress --mixed','invariance'],
    'songs': ['relative','song_transfer','uncertainty'],
    'teachers': ['teachers','direction46'],
    'singers': ['vocalset','vowels46','air46'],
    'channels': ['channels','channel_fit','pitch_control','calibration','duration'],
    'contact': ['avid','transfer','pulses --corpus','pulses','contactnet','contact_transfer','contact_direction'],
    'rooms': ['rooms','room_fit','room_train','unseen_rooms','branches46'],
    'angles': ['angles46','restore46'],
    'confidence': ['certainty46','consensus46'],
    'light': ['light46','binary46'],
    'tester': ['frozen46','switch46'],
    'report': ['export46','dashboard','audit46 -v'],
    # Optional follow-up. Freeze the original tables before inspecting audio or fitting cuts.
    'light-study': ['matrix46','light_audio46','light_cases46','light_plots46','light_effects46',
                    'light_intervene46','light_bounds46','light_cues46','light_detector46',
                    'light_report46','light_test46 -v']
}


def environment():
    env = os.environ.copy()
    env.update(OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONUTF8='1',
               HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',HF_HOME=str(BENCH/'obj/weight043/hf'))
    env['PYTHONPATH'] = os.pathsep.join(str(BENCH/q) for q in
        ('train046','train045','train044','obj/weight043/packages',
         'obj/kit-build/WeightLab/runtime/packages','.','obj/arrow'))
    return env


def status():
    checks = {'inputs/*/*.npz':1882,'classic/*/*.npz':990,'nets/*/*.npz':990,
              'crossnet/*/*.npz':990,'*-shortlist.csv':5,'objectives/*/*.npz':625,'temporal/*.npz':180,
              'mixed/*.npz':37,'vvd/measure/*.npz':84,'vocalset/inputs/*.npz':400,
              'channels/[0-9]*.npz':130,'contour/*/neural-*.npz':432,
              'avid/records/*.npz':800,'pulses/ptdb/*.npz':940,'pulses/libri/*.npz':130,
              'contact-models/*.npz':72,'room-test/[0-9]*.npz':130,
              'unseen-rooms/[0-9]*.npz':130,'angles/[0-9]*.npz':130,'file-estimator.npz':1}
    for pattern,n in checks.items():
        note = ' offered, alignment required' if pattern.startswith('avid/') else ''
        print(f'{len(list(ROOT.glob(pattern))):5} / {n:4}   {pattern}{note}')
    print('Run audit46 after all stages for completion checks.')


def run(start,stop):
    env = environment()
    logs = ROOT/'logs'
    logs.mkdir(parents=True,exist_ok=True)
    begun = False
    for stage,commands in STAGES.items():
        if stage==start:
            begun = True
        if not begun:
            continue
        for line in commands:
            key,*args = line.split()
            dest = logs/(line.replace(' ','-')+'.log')
            print(stage,line,flush=True)
            t = time.monotonic()
            cmd = [sys.executable,'-B','-u',str(HERE/(key+'.py')),*args]
            with dest.open('w',encoding='utf-8') as out:
                result = subprocess.run(cmd,cwd=BENCH,env=env,stdout=out,stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError(f'{line} failed. Read {dest}')
            print(f'  {time.monotonic()-t:.1f} seconds',flush=True)
        if stage==stop:
            break


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--status',action='store_true')
    parser.add_argument('--start',choices=STAGES,default='signals')
    parser.add_argument('--stop',choices=STAGES,default='report')
    args = parser.parse_args()
    if args.status:
        status()
    elif list(STAGES).index(args.start)>list(STAGES).index(args.stop):
        parser.error('Choose the start before the stop stage.')
    else:
        run(args.start,args.stop)
