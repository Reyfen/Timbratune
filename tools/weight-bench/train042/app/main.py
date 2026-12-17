"""WeightLab 0.4.2 portable job runner. No network access or installers."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import traceback
from contextlib import contextmanager

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'
PLAN=ROOT/'plan.json'
STOP=ROOT/'PAUSE.request'
OUT.mkdir(exist_ok=True)
os.environ['OMP_NUM_THREADS']='4'
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='4'


def log(line):
    s=time.strftime('%H:%M:%S')+'  '+str(line)
    print(s,flush=True)
    with open(OUT/'training.log','a',encoding='utf-8') as f:
        f.write(s+'\n')


def stop():
    if STOP.exists():
        STOP.unlink()
        raise InterruptedError


@contextmanager
def lock():
    import msvcrt
    with open(OUT/'running.lock','a+b') as f:
        if f.tell()==0:
            f.write(b'1')
            f.flush()
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            raise RuntimeError('Another session is active in this folder. Let it finish or pause it.') from None
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


def sha(path):
    with open(path,'rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def verify(full):
    hashes=json.loads((ROOT/'integrity.json').read_text('utf-8'))
    log('Checking bundle files'+(' including CUDA libraries' if full else ' and training data'))
    for filename,h in hashes.items():
        p=ROOT/filename
        if filename=='plan.json':
            if sha(p)!=h:
                log('Custom plan detected. Use the same plan on both PCs.')
        elif not p.is_file() or ((full or not filename.startswith('runtime/')) and sha(p)!=h):
            raise RuntimeError(f'Missing or damaged file {filename}. Extract the entire original ZIP again.')
    plan=json.loads(PLAN.read_text('utf-8-sig'))
    q=plan['queues']
    if (sorted(q['remote']+q['local'])!=list(range(5)) or sorted(q['all'])!=list(range(5))
            or plan['device'] not in ('auto','cpu','cuda') or len(plan['epochs'])!=6
            or len(plan['lr'])!=6 or min(plan['epochs'])<1 or len(plan['thresholds'])!=4
            or sorted(set(plan['thresholds']))!=plan['thresholds'] or not plan['seeds']
            or len(set(plan['seeds']))!=len(plan['seeds']) or min(plan['seeds'])<0
            or min(plan['window_batch'],plan['record_batch'],plan['patience'])<=0):
        raise ValueError('Invalid plan. Check the queue split, device, model settings and seeds.')
    job_plan={k:v for k,v in plan.items() if k not in ('cpu_threads','device','default_queue','queues')}
    identity=hashlib.sha256(json.dumps([job_plan,{k:v for k,v in hashes.items() if k.startswith(('data/','app/','runtime/'))}],sort_keys=True).encode()).hexdigest()[:16]
    return plan,identity


def choose_device(torch,plan,force_cpu):
    torch.set_num_threads(plan['cpu_threads'])
    if force_cpu or plan['device']=='cpu':
        return 'cpu'
    try:
        if not torch.cuda.is_available():
            raise RuntimeError('CUDA not available')
        x=torch.randn(4,4,device='cuda')
        (x@x).sum().item()
        log('GPU   '+torch.cuda.get_device_name()+'   CUDA '+str(torch.version.cuda))
        return 'cuda'
    except Exception as e:
        if plan['device']=='cuda':
            raise
        log('GPU unavailable. Switching to CPU automatically. '+str(e))
        return 'cpu'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['start','test','merge','verify'])
    parser.add_argument('queue',nargs='?',choices=['remote','local','all'])
    parser.add_argument('--cpu',action='store_true')
    args=parser.parse_args()
    log('Timbratune 0.4.2   |   offline weight research')
    plan,identity=verify(args.action in ('test','verify'))
    import torch
    from dataset import read,split
    from models import STAGES,network
    from trainer import one_job
    from reports import combine,report,export,check_predictions
    d=read(ROOT/'data/corpus.npz')
    for fold in range(5):
        split(d,fold)
    device=choose_device(torch,plan,args.cpu)
    log(f'Bundle {identity}    PyTorch {torch.__version__}    Device {device}')
    log('556 inputs, 5 speaker-disjoint folds, 32 TT captures held out')
    if args.action=='verify':
        log('File checks and data validation passed.')
        return
    def jobs(role):
        return {f'fold-{k}-seed-{s}':(k,s) for s in plan['seeds'] for k in plan['queues'][role]}
    folder=OUT/identity
    folder.mkdir(exist_ok=True)
    def merge():
        candidates=[]
        for role in ('local','remote'):
            filename='RETURN-'+role+'.zip'
            p=folder/filename if (folder/filename).is_file() else ROOT/filename
            if not p.is_file():
                raise RuntimeError('Copy '+filename+' beside the launchers before merging.')
            candidates.append(p)
        records=combine(candidates,identity,d,jobs('all'))
        report(records,d,plan,folder/'merged')
        combined=folder/'merged'/'RESULTS.txt'
        (OUT/'RESULTS.txt').write_bytes(combined.read_bytes())
        log('All folds verified. Combined report   '+str(OUT/'RESULTS.txt'))
    if args.action=='merge':
        merge()
        return
    if args.action=='test':
        from tempfile import TemporaryDirectory
        import numpy as np
        import shutil
        with TemporaryDirectory(dir=OUT) as tmp:
            p=Path(tmp)
            for name in STAGES:
                net=network(name)
                log(f"{name}   {sum(v.numel() for v in net.parameters()):,} parameters")
            one_job(d,plan,0,123,p,device,log,stop,quick=True)
            blob=(p/'heldout.npz').read_bytes()
            r=check_predictions(blob,d,0)
            # Reload each stage in a fresh object and reproduce every prediction.
            one_job(d,plan,0,123,p,device,log,stop,quick=True)
            r2=check_predictions((p/'heldout.npz').read_bytes(),d,0)
            for name in r:
                np.testing.assert_allclose(r[name],r2[name],atol=.0002,rtol=.0002)
            report({'smoke':r},d,plan,p/'test')
        log('PASS   Verification, six training stages, checkpoint reload and reporting.')
        return
    role=args.queue or plan['default_queue']
    queue=jobs(role)
    log(f'{role.upper()}    {len(queue)} jobs    {len(queue)*6} fits    Results {folder}')
    log('Pause with PAUSE.cmd. Run the same launcher again to resume.')
    records={}
    for i,(name,(k,s)) in enumerate(queue.items(),1):
        stop()
        job=folder/'jobs'/name
        log(f'Job {i}/{len(queue)}    {name}')
        if not (job/'complete.json').exists():
            try:
                meta=one_job(d,plan,k,s,job,device,log,stop)
            except torch.cuda.OutOfMemoryError:
                if plan['device']!='auto' or device!='cuda':
                    raise
                log('GPU memory exhausted. Resuming the job on CPU.')
                device='cpu'
                meta=one_job(d,plan,k,s,job,device,log,stop)
            log(f"  Job trained in {meta['seconds']:.1f} s")
        else:
            log('  Previously completed. Checking predictions.')
        records[name]=check_predictions((job/'heldout.npz').read_bytes(),d,k)
        report(records,d,plan,folder/role)
    target=export(folder,role,identity,queue,folder/role,d)
    log('Saved   '+str(target))
    log('Read '+str(folder/role/'RESULTS.txt'))
    if role=='remote':
        import shutil
        shutil.copyfile(target,OUT/target.name)
        if (ROOT/'RETURN-local.zip').exists() or (folder/'RETURN-local.zip').exists():
            import zipfile
            here=folder/'RETURN-local.zip'
            with zipfile.ZipFile(here if here.exists() else ROOT/'RETURN-local.zip') as archive:
                matching=json.loads(archive.read('index.json'))['id']==identity
            if matching:
                merge()
            else:
                log('Different plan from the included local jobs. Run TRAIN-LOCAL then MERGE for this plan.')
        log('Take back   '+str(OUT/target.name))
    elif role=='all':
        (OUT/'RESULTS.txt').write_bytes((folder/role/'RESULTS.txt').read_bytes())
    log('DONE   '+role)
    (OUT/('LATEST-'+role+'.txt')).write_text(str(target.relative_to(ROOT))+'\n',encoding='utf-8')


if __name__=='__main__':
    try:
        with lock():
            STOP.unlink(missing_ok=True)
            # Prevent idle sleep only while this process works. Leave the screen alone.
            ctl=ctypes.windll.kernel32.SetThreadExecutionState
            ctl(0x80000001)
            try:
                main()
            finally:
                ctl(0x80000000)
    except (KeyboardInterrupt,InterruptedError):
        log('Paused. Run the same launcher to resume from the last saved epoch.')
        sys.exit(0)
    except Exception:
        log(traceback.format_exc())
        log('See results/training.log. Check extraction, available memory and the NVIDIA driver.')
        sys.exit(1)
