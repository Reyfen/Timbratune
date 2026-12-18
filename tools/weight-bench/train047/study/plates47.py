"""Scientific figures for the five-way study. No sound or listener identities are exported."""
from functools import lru_cache
import numpy as np
from PIL import Image,ImageDraw
from cohorts47 import read,S,dense,GROUPS,LABELS
from light_plots46 import font,spectrogram,colors,INK,SUB
from light_audio46 import waves

PALETTE = ['#006f65','#b03d20','#475e82','#844899','#006795']
KEYS = dict(zip(GROUPS,PALETTE))
LABEL = dict(zip(GROUPS,LABELS))
KEYS['near_heavy'] = SUB
LABEL['near_heavy'] = 'Nearby medium → heavy'
PAPER = '#fcfcfa'
LINE = '#d7e1e2'
font = lru_cache(None)(font)


def canvas(w,h):
    image = Image.new('RGB',(w,h),PAPER)
    pen = ImageDraw.Draw(image)
    def text(x,y,value,size=19,color=INK,bold=False,anchor='lt'):
        pen.text((x,y),value,font=font(size,bold),fill=color,anchor=anchor)
    return image,pen,text


def sheet(selection,heading,deck,file,width):
    x = read('examples')
    rows = x[x.set==selection]
    assert len(rows)>=2 and rows.cost.max()<1000
    data = read('readers').query('path==0')
    step = (width-118)//len(rows)
    w = step-22
    page,pen,label = canvas(width,1180)
    label(45,28,'TIMBRATUNE     /     0.4.6     /     ACOUSTIC COMPARISON',17,'#00675e',True)
    label(43,63,heading,36,INK,True)
    label(45,124,deck,19,SUB)
    for k,t in enumerate(['Original speech   ·   0–4 kHz','Low frequencies   ·   0–1 kHz   ·   H1 and H2 marked at center',
                          'After inverse filtering   ·   0–1 kHz']):
        label(88,300+k*221,t,19,INK,True)
        for f in [0,.5,1.]:
            label(73,341+168*(1-f)+221*k,f'{f*(4 if k==0 else 1):g}k',17,SUB,False,'rm')
    for j,row in enumerate(rows.itertuples()):
        x0 = 88+j*step
        r = data.iloc[row.number]
        col = KEYS[r.cohort] if selection!='identical_votes' else INK
        name = 'Medium → medium' if r.cohort=='nearby' else LABEL[r.cohort]
        label(x0,175,r.code+'   '+(name if selection!='identical_votes' else f'{r.seconds:.2f} seconds'),20,col,True)
        label(x0,213,f'Listeners {r.ref:.2f}   /   Model {r.score:.3f}',18)
        label(x0,244,f'Center {row.f0:.0f} Hz   ·   {row.time:.2f} s',17,SUB)
        v = next(waves(row.number))
        times = row.time+np.linspace(-.30,.30,w)
        orig = spectrogram(v,times)
        adj = spectrogram(v,times,True)
        for k,m in enumerate([orig,orig[-65:],adj[-65:]]):
            top = 341+221*k
            page.paste(colors(m).resize((w,168),Image.Resampling.BILINEAR),(x0,top))
            cx = x0+w//2
            pen.polygon([(cx-6,top-10),(cx+6,top-10),(cx,top-1)],fill=col)
            if k>0:
                for n in [1,2]:
                    y = top+167-round(row.f0*n*166/1000)
                    pen.line([cx-6,y,cx+6,y],fill='black',width=4)
                    pen.line([cx-6,y,cx+6,y],fill='#fff',width=2)
        for ofs,t,anchor in [(0,'−300 ms','lt'),(w//2,'0','mt'),(w,'+300 ms','rt')]:
            label(x0+ofs,966,t,16,SUB,False,anchor)
        label(x0,1011,f'Center  {row.corrected12:+.1f} dB',19,SUB)
        label(x0,1046,f'Whole clip  {r.corrected12:+.1f} dB',22,col,True)
    page.paste(colors(np.linspace(-60,0,290)[None,:]).resize((290,14)),(88,1101))
    label(88,1129,'−60 dB',16,SUB)
    label(378,1129,'0 dB',16,SUB,False,'rt')
    label(412,1096,'Color shows strength relative to each 4 kHz panel peak. The zoom keeps that scale.',18,SUB)
    label(412,1131,'Numbers show corrected H1 minus H2. Only the center frames are matched.',18,SUB)
    page.save(S/file)


def stripe(x,pen,label,left,top,w,h):
    # Equal H1 normalisation in dB. Vertical bars cover the interquartile range of people.
    px = lambda i:left+i*w/11
    py = lambda v:top+h*(6-v)/66
    for v in [0,-20,-40]:
        pen.line((left,py(v),left+w,py(v)),LINE,width=1)
        if left==370:
            label(left-18,py(v),str(v),15,SUB,False,'rm')
    for j in [1,2,4,8,12]:
        label(px(j-1),top+h-3,'H'+str(j),14,SUB,False,'mt')
    col = KEYS[x.group.iloc[0]]
    def coords(y):
        return [(px(i),py(v)) for i,v in enumerate(y)]
    base = coords(x['median'])
    pen.line(base,col,width=3)
    for (a,b),l,u in zip(base,x.low,x.high):
        pen.line((a,py(l),a,py(u)),col,width=2)
        pen.ellipse([a-4,b-4,a+4,b+4],col)


def ladder():
    page,pen,label = canvas(1430,1160)
    label(42,31,'TIMBRATUNE     /     SPECTRAL PROFILES     /     ORIGINAL RECORDINGS',17,'#00675e',True)
    label(40,71,'Where the strength of the first harmonic differs',37,INK,True)
    label(42,131,'Every setting puts H1 at zero. Lower H2 means a stronger first harmonic relative to the second.',21,SUB)
    label(370,196,'Raw harmonics   ·   dB relative to H1',20,INK,True)
    label(900,196,'After resonance correction   ·   dB',20,INK,True)
    curves = read('spectral-curves').query('path==0')
    a = read('readers').query('path==0')
    for i,tag in enumerate(GROUPS):
        top = 236+i*165
        g = a[a.cohort==tag]
        label(42,top+17,LABEL[tag],21,KEYS[tag],True)
        label(42,top+55,f'{len(g)} speakers',18,SUB)
        label(42,top+87,f'Corrected gap   {g.corrected12.median():.2f} dB',18,SUB)
        for name,left in [('raw',370),('adjusted',900)]:
            x = curves[(curves.group==tag)&(curves.metric==name)]
            assert len(x)==12 and x.low.min()>=-56 and x.high.max()<=6
            stripe(x,pen,label,left,top,455,120)
    label(42,1080,'Dots are medians across speakers. The bars span the middle half of speakers at each harmonic.',19,INK)
    label(42,1117,'Each speaker contributes once per harmonic, regardless of recording length. H1 is the pitch frequency, H2 is twice that frequency.',18,SUB)
    page.save(S/'profiles.png')


def overview():
    # Compare every original with the same dB scale. Stable time is not stretched across gaps.
    a = read('readers').query("path==0 and cohort!='rest'")
    width = 1450
    for tag in GROUPS+['near_heavy']:
        g = a[a.cohort==tag].sort_values('corrected12',ascending=False)
        page,pen,label = canvas(width,268+len(g)*170)
        col = KEYS[tag]
        label(40,28,'TIMBRATUNE     /     ORIGINAL SPEECH     /     0.4.6',17,'#00675e',True)
        label(38,63,LABEL[tag],33,col,True)
        label(40,119,'Ordered by corrected H1−H2. Each row spans the entire recording. Time in seconds varies by speaker.',19,SUB)
        label(333,165,'0–1 kHz   ·   40 ms windows',17,INK,True)
        label(885,165,'Corrected H1−H2   ·   10 ms steps',17,INK,True)
        for j,r in enumerate(g.itertuples()):
            x = next(waves(r.number))
            dur = len(x)/16000
            top = 216+170*j
            label(40,top,r.code,23,col,True)
            label(123,top+4,f'{r.seconds:.2f} s    ·    {r.pitch:.0f} Hz',17,SUB)
            label(40,top+43,f'Votes   {r.votes}',18)
            label(40,top+76,f'Mean {r.ref:.2f}    →    {r.score:.3f}',18)
            label(40,top+109,f'Clip median   {r.corrected12:+.2f} dB',17,SUB)
            page.paste(colors(spectrogram(x,np.linspace(.02,dur-.02,471))[-65:]).resize((471,130),Image.Resampling.BILINEAR),(333,top))
            d = dense(r.number)
            for y in [0,10,20]:
                py = top+100-4*y
                pen.line([885,py,1397,py],LINE,width=2)
                label(870,py,str(y),15,SUB,False,'rm')
            for pt in d[d.standard].itertuples():
                px = 885+pt.time/dur*512
                py = top+100-4*np.clip(pt.corrected,-7,24)
                pen.ellipse([px-1.6,py-1.6,px+1.6,py+1.6],fill=col if pt.core else '#a7b5c3')
        label(40,page.height-42,'Darker points mark stable interiors. Gaps lack usable frames. Values beyond −7 to +24 dB sit on the plot edge. Each spectrum spans 60 dB.',17,SUB)
        page.save(S/f'{tag}.png')


if __name__=='__main__':
    sheet('five','Five voices with similar pitch at the center',
        'Each center lies close to a common reference in pitch, three resonance frequencies and level. The surrounding sounds differ.',
        'five.png',1800)
    sheet('identical_votes','The same four votes, three different harmonic patterns',
        'All three received 2, 3, 4 and 4. At the center, pitch spans just 164–173 Hz. The middle voice stands out across the recording.',
        'votes.png',1480)
    sheet('detected_missed','The only two light-side recordings over ten seconds',
        'The centers and the whole-clip harmonic gaps look similar. The model puts the second voice about half a point heavier.',
        'long.png',1320)
    ladder()
    overview()
