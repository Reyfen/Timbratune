"""One independent held-out speaker fold. Checkpoints contain tensors and primitives only."""
from pathlib import Path
import os
import time
import json
import numpy as np
import torch
from torch.nn import functional as F
from dataset import split,scales,Store,batches
from models import STAGES,network,pooled_inputs,fuse_features,value,weighted_loss


def save(path,data):
    temp=path.with_suffix(path.suffix+'.tmp')
    torch.save(data,temp)
    os.replace(temp,path)


def write_json(path,x):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(x,indent=2,allow_nan=False),encoding='utf-8')
    os.replace(tmp,path)


def auxiliary(stage,net,store,ids):
    m,mask,aux,clean,good=store.window_batch(ids)
    if stage=='channel':
        # Reconstruct the original long-term spectral shape in normalized units.
        target=((clean-m)*mask[...,None]).sum(1)/mask.sum(1,keepdim=True)
        return F.smooth_l1_loss(net(m,mask),target,beta=.25)
    # Inject localized feature corruption, never use a class or speaker label.
    # This is an artifact proxy. It does not label natural plosives.
    n,t,b=m.shape
    rand=lambda *s:torch.rand(*s,device=m.device)
    starts=rand(n,3,1)*mask.sum(1)[:,None,None]
    loc=torch.arange(t,device=m.device)[None,None,:]-starts
    affected=((loc>=0)&(loc<(1+rand(n,3,1)*7))).any(1)
    f=torch.arange(b,device=m.device)[None,:]
    kind=rand(n,1)
    profile=torch.where(kind<.4,(f<16)*3.,torch.where(kind<.7,(f>=40)*2.,-2.5))
    damaged=(m+affected[...,None]*profile[:,None,:])*mask[...,None]
    local,drift=net(damaged,mask,aux)
    loc_loss=F.binary_cross_entropy_with_logits(local,(~affected).float(),reduction='none')
    return ((loc_loss*(1+3*affected)*mask).sum()/mask.sum()
            +F.binary_cross_entropy_with_logits(drift[:,0],good))


@torch.no_grad()
def cache(stage,nets,store,size,known):
    for ids in np.array_split(np.arange(len(store.y)),max(1,int(np.ceil(len(store.y)/size)))):
        ix=store.indices(ids)
        if stage=='perceptual':
            known['tab'][ix]=pooled_inputs(nets['channel'],nets['reliability'],*store.record_batch(ids))
        elif stage=='fusion':
            p=nets['perceptual'](known['tab'][ix])
            q=nets['independent'](*store.record_batch(ids))
            known['pair'][ix]=fuse_features(known['tab'][ix],p,q)
        elif stage=='student':
            known['teacher'][ix]=nets['fusion'](known['pair'][ix])


def forward(stage,net,store,r,known):
    if stage=='perceptual':
        return net(known['tab'][store.indices(r)])
    if stage=='fusion':
        return net(known['pair'][store.indices(r)])
    return net(*store.record_batch(r))


@torch.no_grad()
def auxiliary_test(nets,store,test):
    from dataset import window_ids
    r=test[store.d['device'][test]==1]
    ids=window_ids(store.d,r)
    m,mask,aux,clean,good=store.window_batch(ids)
    target=((clean-m)*mask[...,None]).sum(1)/mask.sum(1,keepdim=True)
    shift=nets['channel'](m,mask)
    _,score=nets['reliability'](m,mask,aux)
    return dict(windows=len(ids),raw_band_mae=float(target.abs().mean()),
                corrected_band_mae=float((target-shift).abs().mean()),
                reliability_mae=float((score.sigmoid()[:,0]-good).abs().mean()),
                uncorrected_reliability_mae=float((1-good).mean()))


def one_job(d,plan,fold,seed,folder,device,log,stop,quick=False):
    begin=time.monotonic()
    train,val,test,tt=split(d,fold)
    if quick:
        # Keep a sample from both domains. Never bring held-out data into training.
        train=np.r_[train[:12],train[-8:]]
        val=np.r_[val[:12],val[-8:]]
    folder.mkdir(exist_ok=True,parents=True)
    stats=scales(d,train)
    save(folder/'norm.pt',{k:tuple(torch.tensor(u) for u in v) for k,v in stats.items()})
    store=Store(d,stats,device)
    nets={}
    known={k:torch.empty(len(store.y),n,device=device) for k,n in [('tab',375),('pair',35),('teacher',6)]}
    costs=torch.tensor(plan['cost'],device=device,dtype=torch.float32)
    edges=torch.tensor(plan['thresholds'],device=device)
    info={}
    size=plan['record_batch']
    for pos,stage in enumerate(STAGES):
        stop()
        s=seed+fold*1009+pos*100003
        torch.manual_seed(s)
        net=network(stage).to(device)
        count=sum(p.numel() for p in net.parameters())
        best_file=folder/(stage+'.pt')
        history=folder/(stage+'.json')
        restart=folder/(stage+'.resume')
        if stage in ('perceptual','fusion','student'):
            cache(stage,nets,store,size,known)
        if history.exists() and best_file.exists():
            info[stage]=json.loads(history.read_text('utf-8'))
            log(f'  {stage} already complete')
        else:
            window=stage in ('channel','reliability')
            bs=plan['window_batch'] if window else size
            opt=torch.optim.AdamW(net.parameters(),lr=plan['lr'][pos],weight_decay=plan['decay'])
            maximum=1 if quick else plan['epochs'][pos]
            best=float('inf')
            start=best_epoch=0
            logrows=[]
            if restart.exists():
                resume=torch.load(restart,map_location=device,weights_only=True)
                net.load_state_dict(resume['model'])
                opt.load_state_dict(resume['opt'])
                start,best,best_epoch,logrows=(resume[k] for k in ('epoch','best','best_epoch','history'))
                del resume
            log(f'  {stage} | {count:,} parameters | epoch {start}/{maximum}')
            for epoch in range(start,maximum):
                if epoch-best_epoch>=plan['patience']:
                    break
                row={'epoch':epoch+1}
                for training,records in [(True,train),(False,val)]:
                    net.train(training)
                    local_seed=s+epoch+1 if training else s+90000
                    torch.manual_seed(local_seed)
                    total=torch.zeros((),device=device)
                    n=0
                    with torch.set_grad_enabled(training):
                        for ids in batches(d,records,window,bs,local_seed if training else None):
                            if window:
                                loss=auxiliary(stage,net,store,ids)
                            else:
                                logits=forward(stage,net,store,ids,known)
                                teacher=known['teacher'][store.indices(ids)] if stage=='student' else None
                                loss=weighted_loss(logits,*store.labels(ids),costs,edges,plan['temperature'],
                                                   plan['penalty'],teacher)
                            if training:
                                opt.zero_grad(set_to_none=True)
                                loss.backward()
                                torch.nn.utils.clip_grad_norm_(net.parameters(),2.)
                                opt.step()
                            total+=loss.detach()*len(ids)
                            n+=len(ids)
                    row['fit' if training else 'val']=float(total/n)
                if not np.isfinite([row['fit'],row['val']]).all():
                    raise ArithmeticError(f'{stage} diverged at {epoch+1}')
                logrows.append(row)
                if row['val']<best-1.e-5:
                    best,best_epoch=row['val'],epoch+1
                    save(best_file,{k:v.detach().cpu() for k,v in net.state_dict().items()})
                save(restart,dict(epoch=epoch+1,model=net.state_dict(),opt=opt.state_dict(),
                                  best=best,best_epoch=best_epoch,history=logrows))
                if (epoch+1)%5==0 or epoch==0:
                    log(f"    epoch {epoch+1}   fit {row['fit']:.4f}   validation {row['val']:.4f}")
                stop()
            info[stage]=dict(parameters=count,best_epoch=best_epoch,best_loss=best,history=logrows)
            write_json(history,info[stage])
            restart.unlink(missing_ok=True)
        net.load_state_dict(torch.load(best_file,map_location='cpu',weights_only=True))
        nets[stage]=net.eval()
        log(f"    selected epoch {info[stage]['best_epoch']}")
    ids=np.r_[test,tt]
    results={}
    with torch.no_grad():
        for stage in STAGES[2:]:
            outputs=torch.cat([forward(stage,nets[stage],store,r,known) for r in batches_fixed(ids,size)])
            results[stage]=torch.cat([outputs[:,:5].softmax(-1),value(outputs)[:,None]],1).cpu().numpy()
    assert all(np.isfinite(v).all() for v in results.values())
    with open(folder/'heldout.tmp','wb') as f:
        np.savez(f,index=ids,**results)
    os.replace(folder/'heldout.tmp',folder/'heldout.npz')
    meta=dict(fold=fold,seed=seed,fit=len(train),val=len(val),test=len(test),private=len(tt),
              device=str(device),seconds=round(time.monotonic()-begin,3),quick=quick,
              auxiliary=auxiliary_test(nets,store,test))
    write_json(folder/'complete.json',meta)
    return meta


def batches_fixed(ids,size):
    for i in range(0,len(ids),size):
        yield ids[i:i+size]
