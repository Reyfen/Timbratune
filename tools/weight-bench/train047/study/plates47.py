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


def reversals():
    a = read('readers').query('path==0').set_index('code')
    b = read('readers').query('path==1').set_index('code')
    page,pen,label = canvas(1510,935)
    label(45,28,'TIMBRATUNE     /     0.4.6     /     LIGHT AND NEARBY MEDIUM',17,'#00675e',True)
    label(43,65,'The model puts the lightest two voices on the heavier side',36,INK,True)
    label(45,121,'Listeners rated both R031 and R072 lighter than R029. The model reversed both comparisons on the original and simulated paths.',20,SUB)
    label(45,175,'Full recording    ·    0–1 kHz',19,INK,True)
    label(814,175,'Weight rating    ·    detail from 4.5 to 2.0',19,INK,True)
    px = lambda v:820+245*(4.5-v)
    for v in np.arange(4.5,1.9,-.5):
        x = px(v)
        pen.line([x,251,x,824],LINE,width=2)
        label(x,220,f'{v:g}',17,SUB,False,'mt')
    label(820,848,'← Heavier',17,SUB,False)
    label(px(2),848,'Lighter →',17,SUB,False,'rt')
    for i,code in enumerate(['R031','R072','R029']):
        r = a.loc[code]
        top = 255+i*198
        x = next(waves(r.number))
        y = spectrogram(x,np.linspace(.02,r.seconds-.02,460))[-65:]
        page.paste(colors(y).resize((460,146),Image.Resampling.BILINEAR),(278,top))
        label(45,top,code+'    '+f'{r.seconds:.2f} s',22,INK,True)
        label(45,top+42,f'{r.pitch:.0f} Hz   ·   {r.corrected12:.2f} dB',19,SUB)
        label(45,top+84,'Votes',17,SUB)
        label(45,top+113,r.votes.replace(' ','   '),22,INK,True)
        for j,(k,val,col) in enumerate([('Listeners',r.ref,'#006a60'),('Model',r.score,'#b03d20'),
                                        ('Sim. mic',b.loc[code].score,'#6b4a9d')]):
            cy = top+21+j*52
            left = px(val)
            if not j:
                pen.line([px(r.drop_min),cy,px(r.drop_max),cy],fill='#8dcfc4',width=9)
                pen.polygon([(left-10,cy),(left,cy-10),(left+10,cy),(left,cy+10)],fill=col)
            else:
                pen.ellipse([left-8,cy-8,left+8,cy+8],fill=col)
            label(px(4.5)+10 if val<3.32 else px(2)-10,cy,f'{k}   {val:.3f}',18,col,True,'lm' if val<3.32 else 'rm')
    label(45,863,'The dB values give the corrected H1−H2 gap. Each spectrum covers its own duration and 60 dB range.',17,SUB)
    label(45,898,'Diamonds mark four-vote means. Green bars span the means after dropping one vote. These clips differ in pitch, vowels and duration.',17,SUB)
    page.save(S/'reversals.png')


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
    reversals()
    overview()
