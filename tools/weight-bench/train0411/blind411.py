"""Visual two-alternative forced choice. Render sealed pairs before scoring choices."""
import argparse
import hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from scipy.stats import binomtest
from PIL import Image,ImageDraw
from panel47 import KEEP
from grid import OUT,population
from hybrid049 import read
from light_plots46 import font,spectrogram,colors
from light_audio46 import waves,read as frames,FS
from light_intervene46 import render

ROOT = OUT/'weight0411'
FOLDER = ROOT/'blind'
HERE = Path(__file__).resolve().parent
MODES = ['native','virtual']
SEED = 746123891


def pairs():
    dev = read('dev')
    rng = np.random.default_rng(SEED)
    y = dev['y']
    np.testing.assert_allclose(population('weight').weight.values[KEEP],y)
    with np.load(OUT/'weight0410/heldout.npz') as data:
        base = data['center-and-mic']
    rows = []
    for path,mode in enumerate(MODES):
        score = base[:,path]
        st = dev['x'][:,path,0]*12
        mid = (score>=3.4)&(score<4.6)
        a = np.flatnonzero(mid&(y<3.4))
        b = np.flatnonzero(mid&(y>=3.4)&(y<4.6))
        gap = abs(score[a,None]-score[b])
        pitch = abs(st[a,None]-st[b])
        i,j = linear_sum_assignment(gap+.02*pitch+100*(gap>.05))
        assert len(i)==len(a) and (gap[i,j]<=.05).all()
        for number,k in enumerate(rng.permutation(len(i)),1):
            u,v = rng.permutation([a[i[k]],b[j[k]]])
            rows.append(dict(mode=mode,trial=mode[0].upper()+str(number),path=path,
                             left=KEEP[u],right=KEEP[v],pL=score[u],pR=score[v],yL=y[u],yR=y[v],
                             secondsL=dev['seconds'][u],secondsR=dev['seconds'][v],
                             diffST=st[u]-st[v],answer='L' if y[u]<3.4 else 'R'))
    return pd.DataFrame(rows)


def tiles(i,path):
    x = list(waves(i))[path]
    f = frames(i,path)
    assert abs(float(f['seconds'])-len(x)/FS)<.001
    # A common duration at the densest stable voiced portion. Never select by model error.
    width = min(2.4,len(x)/FS)
    t = f['features'][f['support'],0]
    starts = np.linspace(0,len(x)/FS-width,100)
    start = starts[((t>=starts[:,None])&(t<starts[:,None]+width)).sum(1).argmax()]
    times = np.linspace(start,start+width,580,endpoint=False)
    def image(a):
        return colors(a).resize((580,218),Image.Resampling.BILINEAR)
    raw = image(spectrogram(x,times))
    flat = image(spectrogram(render(x,'fixed160'),times))
    # Rows are H1 (bottom) to H12 (top) after formant correction. Relative dB within frame.
    h = f['adjusted'][f['support']]
    h = h[np.linspace(0,len(h)-1,580).round().astype(int)]
    band = colors((h-h.max(1,keepdims=True)).T[::-1]).resize((580,108),Image.Resampling.NEAREST)
    return raw,flat,band


def draw():
    FOLDER.mkdir(exist_ok=True,parents=True)
    t = pairs()
    t.to_csv(FOLDER/'key.csv',index=False)
    for r in t.itertuples():
        if all((FOLDER/f'{r.trial}-{k}.png').exists() for k in ('raw','controlled')):
            continue
        v = [tiles(i,r.path) for i in [r.left,r.right]]
        for k in ['raw','controlled']:
            p = Image.new('RGB',(1220,278 if k=='raw' else 394),'#f4f7f7')
            d = ImageDraw.Draw(p)
            for x,label,imgs in zip([20,620],['L','R'],v):
                d.text((x,8),r.trial+'    /    '+label,font=font(20,True),fill='#142f40')
                p.paste(imgs[0 if k=='raw' else 1],(x,44))
                if k!='raw':
                    p.paste(imgs[2],(x,270))
            p.save(FOLDER/f'{r.trial}-{k}.png')
        print('Rendered',r.trial,flush=True)
    print('Pair key SHA256',hashlib.sha256((FOLDER/'key.csv').read_bytes()).hexdigest())


def unseal():
    key = FOLDER/'key.csv'
    votes = pd.read_csv(HERE/'choices.csv')
    assert set(votes.columns)=={'trial','raw','controlled'}
    t = pd.read_csv(key)
    pd.testing.assert_frame_equal(t,pairs(),check_dtype=False)
    assert set(votes.trial)==set(t.trial) and votes[['raw','controlled']].isin(['L','R']).all().all()
    result = t.merge(votes,on='trial',validate='one_to_one')
    result['gap'] = abs(result.pL-result.pR)
    result['pitch'] = np.where(result.diffST>0,'L','R')
    result['lower'] = np.where(result.pL<result.pR,'L','R')
    out = []
    for k in ['raw','controlled','pitch','lower']:
        for name,g in result.groupby('mode'):
            right = int((g[k]==g.answer).sum())
            total = len(g)
            test = binomtest(right,total,alternative='greater')
            lo,hi = binomtest(right,total).proportion_ci()
            out.append(dict(mode=name,method=k,n=total,correct=right,chance=test.pvalue,lo=lo,hi=hi))
    result.to_csv(ROOT/'pairs.csv',index=False)
    pd.DataFrame(out).to_csv(ROOT/'visual.csv',index=False)
    print(pd.DataFrame(out).round(3).to_string(index=False))


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('stage',choices=['draw','score'])
    draw() if parser.parse_args().stage=='draw' else unseal()
