"""Audit provenance, direction conventions, exposure, the listening panel and saved replays."""
import base64
import hashlib
import json
import re
import subprocess
from pathlib import Path
import numpy as np
import pandas as pd
import soundfile as sf
from freeze import KEYS,DEST,OUT,verify
from external049 import attributes,examples,votes
from sources049 import labels
from blind049 import make,parse
from vctk import selected


def table(name):
    return pd.read_csv(DEST/(name+'.csv'))


def check_replay(corpus,lock):
    from score import score
    s = table(corpus+'-scores')
    assert s.id.nunique()==len(s)=={'libri':740,'vctk':1217}[corpus]
    assert s.lock.eq(lock).all()
    subset = s.iloc[np.linspace(0,len(s)-1,7).astype(int)]
    replay = score([DEST/corpus/(k+'.flac') for k in subset.id],lock)
    np.testing.assert_allclose(replay[KEYS],subset[KEYS],atol=.00001)
    x = examples(corpus,lock)['long']
    assert len(x)=={'libri':740,'vctk':88}[corpus] and x.index.is_unique
    for a in x.itertuples():
        path = DEST/corpus/(a.id+'.flac')
        secs = sf.info(str(path)).duration
        assert secs>10 and abs(secs-a.seconds)<.0001
    return x


def check_primary(x):
    labels = attributes()
    a = labels[(labels.attr=='Thin')&labels.left.isin(x.index)&labels.right.isin(x.index)]
    assert a.pair.is_unique and len(a)==307
    assert len(set(a.left)|set(a.right))==79
    records = table('vctk-order').query('attr=="Thin" and sample=="long" and subset=="all"')
    for key in KEYS:
        v = x[key].to_dict()
        wins = sum(v[row.left]>v[row.right] for row in a.itertuples())
        assert wins==records.set_index('model').loc[key,'hits']
        assert wins==dict(mean=138,phase=135,adjusted=135,duration=129)[key]
    assert table('thin-pitch').query('subset=="opposed"').iloc[0].adjusted==14
    assert len(set(x.index)&set(table('readers').speaker_id.astype(str)))==0
    assert table('shared-labels').query('label=="Bright"').iloc[0].opposite==206
    paired = table('paired-microphones').set_index('model')
    assert paired.flipped.to_list()==[48,34,34,34,92]
    assert (paired.both_correct+paired.both_wrong+paired.flipped==307).all()
    for source in ['vctk','libri']:
        m = table(source+'-brightness').query('sample=="long" and subset=="near"')
        assert len(m)==5 and (m.hits<=m.pairs).all() and (m.lo_mean<=m.hi_mean).all()
    assert len(table('bridge'))==1 and table('bridge').iloc[0].overlap==40


def check_panel():
    token,items = make()
    keys = [v['key'] for v in items]
    page = (DEST/'listen.html').read_text(encoding='utf-8')
    assert token in page and 'STUDY_TOKEN' not in page
    assert all(v['id'] not in page for v in items)
    audio = json.loads(page.split('const audio = ',1)[1].split(', panel=',1)[0])
    assert len(audio)==48
    for key in keys:
        assert hashlib.sha256(base64.b64decode(audio[key])).hexdigest()[:16]==key
    # In-memory fixtures only. No generated votes are written to the study.
    answer = dict(panel=token,session='test',answers=[dict(key=k,value=4.) for k in keys+keys[:4]])
    answer['answers'][0]['value'] = 3.
    answer['answers'][5]['value'] = None
    d,gaps = parse(answer,token,keys)
    assert len(d)==47 and d[keys[0]]==3.5 and sum(gaps)==1 and len(gaps)==4
    answer['answers'][0]['value'] = 10
    try:
        parse(answer,token,keys)
    except ValueError:
        pass
    else:
        raise AssertionError('Out-of-range vote accepted')
    template = Path(__file__).with_name('listen.html').read_text(encoding='utf-8')
    js = template.split('<script>')[1].split('</script>')[0]
    subprocess.run(['node','--check'],input=js.encode('utf-8'),check=True)
    subprocess.run(['node',str(Path(__file__).with_name('test_listen.cjs'))],check=True)


def check_graph():
    from panel47 import KEEP,load
    votes0,old = load()
    df = table('legacy032')
    assert len(df)==250
    for j,path in enumerate(['Original recordings','Simulated microphone']):
        d = df[df.path==path]
        assert list(d.reader)==[f'R{i+1:03d}' for i in KEEP]
        np.testing.assert_allclose(d.listener,votes0[KEEP].mean(1))
        np.testing.assert_allclose(d.raw,old['0.3.2'][KEEP,j])
        assert int(d.out_of_range.sum())==[1,2][j]
        assert int((d.absolute>1).sum())==[49,60][j]
    html = (DEST/'legacy032.html').read_text(encoding='utf-8')
    assert html.count('<title>R')==14*125


def main():
    lock = verify()
    labels()
    assert len(votes())==900
    assert all((DEST/'vctk'/Path(f.filename).name).exists() for f,_ in selected())
    x = check_replay('vctk',lock)
    y = check_replay('libri',lock)
    assert len(y.join(votes()).query('bright>=4.5'))==100
    check_primary(x)
    check_panel()
    check_graph()
    for file in ['index.html','legacy032.html']:
        content = (DEST/file).read_text(encoding='utf-8')
        for href in re.findall('href="([^"]+)"',content):
            if href.startswith('#'):
                assert 'id="'+href[1:]+'"' in content
            elif not href.startswith('https://'):
                assert (DEST/href).is_file()
        if file=='index.html':
            assert content.count('<circle ')==3*740
    print('Checked 828 long readers, 307 comparisons, 250 archived plot points and 48 blind clips.')


if __name__=='__main__':
    main()
