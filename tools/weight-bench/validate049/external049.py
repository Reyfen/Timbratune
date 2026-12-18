"""Evaluate the frozen scores against two separate panels of human speaker judgments."""
from argparse import ArgumentParser
import re
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from freeze import KEYS,DEST,OUT,verify
from vctk import FIXTURES

MODELS = KEYS+['pitch_only']
NBOOT = 5000
SEED = 490503


def examples(corpus,lock):
    p = pd.read_csv(DEST/f'{corpus}-scores.csv',dtype={'speaker':str})
    assert p.id.is_unique and p.lock.eq(lock).all()
    assert p.pitch.between(30,800).all()
    p['st'] = 12*np.log2(p.pitch)
    p['pitch_only'] = -p.st
    if corpus=='libri':
        m = pd.read_csv(DEST/'readers.csv',dtype={'speaker_id':str})
        p = p.merge(m,on='id',validate='one_to_one')
        assert (p.speaker==p.speaker_id).all()
        old = pd.read_csv(OUT/'vi.tsv',sep='\t').wav_path.str.split('/').str[2]
        assert not set(old)&set(p.speaker)
        return {k:g.set_index('speaker') for k,g in p.groupby('condition')}
    assert not set(p.speaker)&FIXTURES
    p['sentence'] = p.id.str.split('_').str[1]
    p['device'] = p.id.str.split('_').str[2]
    a = p[p.device=='mic1']
    b = p[p.device=='mic2']
    ref = a[a.sentence=='023'].set_index('speaker').sort_index()
    other = b[b.sentence=='023'].set_index('speaker').sort_index()
    long = ref[ref.seconds>10]
    second = a[a.sentence=='021'].set_index('speaker').sort_index()
    best = a.sort_values(['seconds','id']).drop_duplicates('speaker',keep='last').set_index('speaker')
    text = pd.read_csv(DEST/'transcripts.csv',dtype={'sentence':str})
    common = text[(text.sentence=='023')&text.common].speaker
    return {'long':long,'identical':long[long.index.isin(common)],'all023':ref,'long-mic2':other[other.index.isin(long.index)&(other.seconds>10)],
            'longest':best[best.seconds>10],'second':second,
            'short':a[a.sentence=='003'].set_index('speaker').sort_index()}


def attributes():
    records = []
    for name in ['train','seen','unseen']:
        for line in (DEST/f'{name}.txt').read_text(encoding='utf-8-sig').splitlines():
            if not line:
                continue
            label,raw = line.split(':')
            desc,block = label.split('_')
            pairs = re.findall(r'([a-z0-9]+)\|([a-z0-9]+)',raw)
            assert len(pairs)==line.count('|')
            for left,right in pairs:
                assert left!=right
                records.append(dict(attr=desc,block=block,source=name,left=left,right=right,
                                    pair='|'.join(sorted((left,right)))))
    data = pd.DataFrame(records).drop_duplicates(['attr','left','right'])
    conflict = data.duplicated(['attr','pair'],keep=False)
    fixture = data.left.isin(FIXTURES)|data.right.isin(FIXTURES)
    tab = data.assign(excluded=fixture,contradictory=conflict,usable=~fixture&~conflict)
    tab.groupby('attr').agg(total=('pair','size'),conflicts=('contradictory','sum'),
                            fixtures=('excluded','sum'),kept=('usable','sum')).to_csv(DEST/'screen.csv')
    return data[~fixture&~conflict].reset_index(drop=True)


def votes():
    d = pd.read_csv(DEST/'dreamvoice.csv',dtype={'speaker_id':str}).set_index('speaker_id')
    c = d.loc[:,'Very Dark (Rich)':'Very Bright (Thin)']
    assert c.shape==(900,6) and (c.sum(1)==8).all() and c.index.is_unique
    return pd.DataFrame({'bright':c.to_numpy()@np.arange(1,7)/8},index=c.index)


def draws(n):
    return np.random.default_rng(SEED).multinomial(n,np.full(n,1/n),size=NBOOT).astype(float)


def direction(z):
    return .5+.5*np.sign(z)


def output(rows,group,values,rep):
    for j,key in enumerate(MODELS):
        result = dict(group,model=key,value=values[j])
        for i,k in enumerate(['mean','duration']):
            result['vs_'+k] = values[j]-values[i]
            lo,hi = np.nanquantile(rep[:,j]-rep[:,i],[.025,.975])
            result['lo_'+k] = lo
            result['hi_'+k] = hi
        rows.append(result)


def pairs(rows,info,x,i,j,sign,kind,bootstrap=True):
    # i and j are a listener-ordered pair. Sign +1 predicts a heavier right speaker.
    if len(i)==0:
        return
    ids,inv = np.unique(np.r_[i,j],return_inverse=True)
    s = x[MODELS].to_numpy()
    d = sign*(s[j]-s[i])
    h = direction(d)
    row = dict(info,subset=kind,speakers=len(ids),pairs=len(i))
    if bootstrap:
        lhs,rhs = np.split(inv,2)
        w = draws(len(ids))
        # One multinomial draw per speaker reused on all edges and for all models.
        total = np.zeros((NBOOT,len(MODELS)+1))
        for lo in range(0,len(i),512):
            sl = slice(lo,lo+512)
            z = w[:,lhs[sl]]*w[:,rhs[sl]]
            total[:,:-1] += z@h[sl]
            total[:,-1] += z.sum(1)
        with np.errstate(invalid='ignore'):
            rep = total[:,:-1]/total[:, -1:]
        output(rows,row,h.mean(0),rep)
    else:
        for k,name in enumerate(MODELS):
            rows.append(dict(row,model=name,value=h[:,k].mean()))
    for r,k in zip(rows[-len(MODELS):],range(len(MODELS))):
        r.update(hits=h[:,k].sum(),ties=(d[:,k]==0).sum(),wins=((h[:,k]>h[:,0])).sum(),
                 losses=((h[:,k]<h[:,0])).sum(),backwards_half=(d[:,k]<-.5).sum() if k<4 else np.nan)


def relative(sets,links):
    rows = []
    for sample,x in sets.items():
        edges = links[links.left.isin(x.index)&links.right.isin(x.index)]
        for attr,sign in [('Thin',-1),('Rich',1),('Slim',-1),('Coarse',1)]:
            selected = edges[edges.attr==attr]
            i = x.index.get_indexer(selected.left)
            j = x.index.get_indexer(selected.right)
            gap = x.st.to_numpy()[j]-x.st.to_numpy()[i]
            group = dict(sample=sample,attr=attr)
            pairs(rows,group,x,i,j,sign,'all')
            for key,mask in [('near',abs(gap)<=2),('opposed',(gap*sign)>2),
                             ('F',selected.block.eq('F').to_numpy()),('M',selected.block.eq('M').to_numpy())]:
                pairs(rows,group,x,i[mask],j[mask],sign,key)
    return pd.DataFrame(rows)


def corr(x,y):
    # Spearman relation. Residual rank correlation controls a quadratic trend in log pitch.
    a = x[MODELS].to_numpy()
    st = x.st.to_numpy()
    z = (st-st.mean())/st.std()
    h = np.column_stack([np.ones(len(z)),z,z*z])
    r = rankdata(np.column_stack([y,a]),axis=0)
    simple = np.corrcoef(r,rowvar=False)[0,1:]
    u = r-h@np.linalg.lstsq(h,r,rcond=None)[0]
    adjusted = np.corrcoef(u,rowvar=False)[0,1:]
    return simple,adjusted


def brightness(sets,d,corpus):
    ranks,rows = [],[]
    for name,g in sets.items():
        x = g.join(d,how='inner').sort_index()
        assert len(x)==len(g) and x.index.is_unique
        y = x.bright.to_numpy()
        st = x.st.to_numpy()
        rank,partial = corr(x,-y)
        for k,key in enumerate(MODELS):
            ranks.append(dict(corpus=corpus,sample=name,model=key,n=len(x),bright=int((y>=4.5).sum()),
                              rho=rank[k],adjusted=partial[k] if key!='pitch_only' else np.nan))
        i,j = np.where(y[None,:]-y[:,None]>=1.)
        info = dict(corpus=corpus,sample=name)
        near = abs(st[i]-st[j])<=2
        for sl,mask in [('separated',np.ones(len(i),bool)),('near',near),
                        ('bright',y[j]>=4.5),('near-bright',near&(y[j]>=4.5))]:
            pairs(rows,info,x,i[mask],j[mask],-1,sl,bootstrap=(sl in ['near','near-bright']))
    return pd.DataFrame(ranks),pd.DataFrame(rows)


def movement(sets,corpus):
    rows = []
    for sample,x in sets.items():
        for key in ['phase','adjusted']:
            d = abs(x[key]-x.duration)
            rows.append(dict(corpus=corpus,sample=sample,model=key,n=len(x),
                             seconds=x.seconds.median(),minimum=x.seconds.min(),maximum=x.seconds.max(),
                             difference=d.mean(),p95=d.quantile(.95),over05=(d>.05).sum()))
    return pd.DataFrame(rows)


def transfer(sets,corpus):
    rows = []
    for second in ['short','long-mic2','second']:
        if second not in sets or 'long' not in sets:
            continue
        a,b = sets['long'].align(sets[second],axis=0,join='inner')
        for k in KEYS:
            d = abs(a[k]-b[k])
            rows.append(dict(corpus=corpus,comparison=second,model=k,n=len(d),mean=d.mean(),
                             median=d.median(),p90=d.quantile(.9),over_one=(d>1).sum()))
    return pd.DataFrame(rows)


def assess(corpus):
    sets = examples(corpus,verify())
    if corpus=='vctk':
        r = relative(sets,attributes())
        r.to_csv(DEST/'vctk-order.csv',index=False)
        print(r.query("sample=='long' and attr=='Thin' and subset in ('near','all')")[
            ['subset','speakers','pairs','model','value','wins','losses']].round(4).to_string(index=False))
    rank,match = brightness(sets,votes(),corpus)
    print(rank.query("sample=='long'").round(4).to_string(index=False))
    for k,data in [('rank',rank),('brightness',match),('movement',movement(sets,corpus)),
                   ('transfer',transfer(sets,corpus))]:
        data.to_csv(DEST/f'{corpus}-{k}.csv',index=False)


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('corpora',nargs='+',choices=['libri','vctk'])
    for corpus in parser.parse_args().corpora:
        assess(corpus)
