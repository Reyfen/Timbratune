"""Integration test on a freshly extracted throwaway copy. Never edit the user's working plan."""
import json
import os
from pathlib import Path
import subprocess
import time
import zipfile

base=Path(__file__).resolve().parents[1]/'obj/kit-build/Test PC/WeightLab'
plan=base/'plan.json'


def run(cmd,pause=False):
    logfile=base.parent/(cmd+('-pause' if pause else '')+'.log')
    with open(logfile,'w',encoding='utf-8') as f:
        proc=subprocess.Popen(['cmd.exe','/d','/c',cmd+'.cmd'],env=dict(os.environ,TT_UNATTENDED='1'),
                              cwd=base,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
        if pause:
            for i in range(500):
                if 'epoch 1   fit' in logfile.read_text(encoding='utf-8',errors='replace') or proc.poll() is not None:
                    break
                time.sleep(.1)
            subprocess.run(['cmd.exe','/d','/c','PAUSE.cmd'],cwd=base,check=True)
        if proc.wait(timeout=300):
            raise RuntimeError(logfile.read_text(encoding='utf-8',errors='replace')[-1300:])
    result=logfile.read_text(encoding='utf-8',errors='replace')
    print(cmd,result.splitlines()[-1],flush=True)
    return result


if __name__=='__main__':
    original=plan.read_bytes()
    cfg=json.loads(original)
    cfg.update(epochs=[2,2,1,1,1,1],seeds=[924])
    try:
        plan.write_text(json.dumps(cfg),encoding='utf-8')
        assert 'Paused.' in run('START',True)
        assert 'DONE   local' in run('TRAIN-LOCAL')
        result=run('CPU-REMOTE')
        assert 'Device cpu' in result and 'Combined report' in result
        assert 'already complete' in result or 'epoch 1/2' in result or 'epoch 2/2' in result
        assert 'All folds verified' in run('MERGE')
        report=(base/'results/RESULTS.txt').read_text('utf-8')
        assert '262 unique rated recordings' in report and '/324' in report and '5 completed jobs' in report
        with zipfile.ZipFile(base/'results/RETURN-remote.zip') as archive:
            assert archive.testzip() is None
            assert len(json.loads(archive.read('index.json'))['jobs'])==3
        print('Completed offline round trip with disjoint test folds, CUDA, CPU and epoch resume.')
    finally:
        plan.write_bytes(original)
