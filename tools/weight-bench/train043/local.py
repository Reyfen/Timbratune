"""Audit local fold files by default. --train reruns the offline 0.4.3 suite."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
OUT = BASE / 'obj/weight043'
KIT = BASE / 'obj/kit-build/WeightLab'
TORCH = KIT / 'runtime/python.exe'
DEFAULT = dict(table='d412009bc9cfe3', sequence='1153b14f457465', robust='9f84fad4882b3b',
               full='5ada28537ee982', anchors='92f87b36835ba2')


def run(script, *args, runtime='bench', identify=False):
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', PYTHONUTF8='1',
               HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', HF_HOME=str(OUT / 'hf'))
    modules = [BASE, BASE / 'obj/arrow']
    if runtime == 'large':
        modules[:0] = [OUT / 'packages', KIT / 'runtime/packages']
    env['PYTHONPATH'] = os.pathsep.join(map(str, modules))
    exe = TORCH if runtime == 'kit' else sys.executable
    cmd = [str(exe), '-B', '-u', '-X', 'utf8', str(HERE / (script+'.py')), *args]
    print('Running', script, *args, flush=True)
    tag = None
    with subprocess.Popen(cmd, cwd=BASE, env=env, stdout=subprocess.PIPE,
                          encoding='utf-8', errors='replace') as proc:
        for line in proc.stdout:
            print(line, end='', flush=True)
            match = re.search(r'weight043[\\/]([0-9a-f]{14})\s*$', line)
            if match:
                tag = match[1]
        if proc.wait():
            raise subprocess.CalledProcessError(proc.returncode, cmd)
    if identify and not tag:
        raise RuntimeError(f'{script} produced no run ID')
    return tag


def train():
    required = [TORCH, KIT / 'data/corpus.npz', BASE / 'obj/camp.onnx', OUT / 'wavlm/model.bin',
                OUT / 'wavlm/config.json', OUT / 'packages/transformers']
    for path in required:
        if not path.exists():
            raise FileNotFoundError(path)
    ids = {}
    ids['table'] = run('learn', runtime='kit', identify=True)
    ids['sequence'] = run('sequence', runtime='kit', identify=True)
    for task in ('controls','intervene'):
        run(task)
    for task in ('represent','transfer_controls','transfer_shift','sections'):
        run(task, runtime='large')
    for key in ('robust', 'full', 'anchors'):
        options = ['--rotate','1','2','3','4'] if key == 'full' else []
        ids[key] = run(key, *options, runtime='kit', identify=True)
    for r in ['2','3','4']:
        tag = run('robust','--rotate',r,runtime='kit',identify=True)
        assert ids['robust'] == tag
    for name in ('balanced', 'richer'):
        run('heldout','--features',name,runtime='kit')
    run('recheck',runtime='kit')
    run('cross_full','conv','branches',runtime='kit')
    run('descriptors', '--pack')
    run('cross_full', 'richer', 'branches', '--target', 'dual', runtime='kit')
    run('cross_full', 'richer', '--target', 'thin', runtime='kit')
    run('readout','--pack',runtime='kit')
    run('transfer_check','--pack',runtime='kit')
    run('probes','--repeats','10')
    run('readout','--repeats','10')
    run('low_capacity')
    run('practice',ids['full'],runtime='kit')
    run('compare',ids['full'],'--private-test',runtime='large')
    (OUT / 'runs.json').write_text(json.dumps(ids, indent=2), encoding='utf-8')
    return ids


def reports(ids):
    run('evaluate',ids['table'],ids['sequence'],ids['robust'],'--report','original-split')
    run('check_controls',ids['table'],ids['sequence'],runtime='kit')
    for key in ('full','robust'):
        run('iterations',ids[key],'--rotations','4')
    run('decisions',ids['full'])
    trials = ('balanced','richer','recheck','full-conv','full-branches')
    run('content',*trials)
    run('switch',*trials)
    run('evidence')
    run('descriptors')
    run('guard',ids['full'])
    run('paired_mics')
    run('advice',ids['full'])
    run('references',ids['anchors'])
    run('matched_speech')
    run('transfer_check',ids['full'])
    run('margins')


def check(ids):
    import pandas as pd
    import numpy as np
    run('test_protocol',runtime='kit')
    run('verify',ids['table'],ids['sequence'],ids['robust'],ids['full'])
    timing = pd.read_csv(OUT / 'timings.csv')
    anchor = pd.read_csv(OUT / 'references-4/jobs.csv')
    assert len(anchor)==480 and not anchor.duplicated(['model','fold','seed','rotation']).any()
    assert (anchor.epoch>0).all() and (anchor.seconds>0).all()
    for r in range(1,5):
        for folder in (OUT / ids['anchors']).iterdir():
            if folder.is_dir():
                assert len(list(folder.glob(f'r{r}-*/out.npz')))==20
    pair = pd.read_csv(OUT / 'personal-pairs.csv')
    assert len(pair)==128 and int(pair.same.sum())==32
    assert np.isfinite(pair[['release','dev','hybrid','neural','assisted']].to_numpy()).all()
    rule = (pair.hybrid*pair.neural>0) & (abs(pair.assisted)>=.2) & (np.sign(pair.assisted)*pair.support>=.1)
    assert np.array_equal(pair.advise,rule)
    assert np.allclose(pair.assisted,.5*(pair.hybrid+pair.neural))
    groups = pd.read_csv(OUT / 'pitch-pairs/pairs.csv')
    assert set(groups[groups.subset=='matched'].n)=={299}
    assert set(groups[groups.subset=='opposed'].n)=={331}
    assert (groups.right<=groups.n).all()
    ranges = pd.read_csv(OUT / 'low-10/ranges.csv')
    assert len(ranges)==8 and (ranges[['Correct','Adjacent','Opposite','Invalid']].sum(axis=1)==130).all()
    assert (OUT / 'speech.html').is_file()
    trials = pd.read_csv(OUT / 'cross/evidence.csv')
    assert set(trials[trials.subset=='large'].n)=={76}
    assert set(trials[trials.subset=='all'].n)=={324}
    control = pd.read_csv(OUT / 'controls/guard-pairs.csv')
    assert len(control)==37*9 and control.groupby('case').size().eq(37).all()
    direction = pd.read_csv(OUT / 'cross/guard.csv')
    totals = direction.groupby(['input','subset']).n.sum()
    assert totals.loc['clean','all']==totals.loc['medium','all']==324
    assert totals.loc['clean','large']==totals.loc['medium','large']==76
    with np.load(OUT / 'sections/scores-4.npz') as data:
        assert all(data[k].shape==(8,4,5) and np.isfinite(data[k]).all() for k in data.files)
    with np.load(OUT / 'controls/estimates.npz') as data:
        assert all(len(data[k])==370 and np.isfinite(data[k]).all() for k in data.files)
    print('Verified fits including references', len(anchor)+timing.fits.sum(),
          'summed job seconds %.1f' % (timing.seconds.sum()+anchor.seconds.sum()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--train', action='store_true', help='Run all local research stages before checks')
    parser.add_argument('--reports', action='store_true', help='Regenerate result tables from stored folds')
    args = parser.parse_args()
    start = time.monotonic()
    path = OUT / 'runs.json'
    ids = train() if args.train else (json.loads(path.read_text('utf-8')) if path.exists() else DEFAULT)
    if args.train or args.reports:
        reports(ids)
    check(ids)
    print('Local audit complete in %.1f seconds' % (time.monotonic()-start))
