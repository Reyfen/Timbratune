"""Plot measured spectrograms and common-pitch controls from local public-corpus waveforms."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd
from PIL import Image,ImageDraw,ImageFont
from matrix46 import DEST
from light_audio46 import read,waves,FIELDS,FS,track,tract
from light_intervene46 import render

INK = '#142f40'
SUB = '#475f71'
PALETTE = np.array([[10,19,43],[27,44,77],[47,73,109],[31,118,136],
                    [34,164,151],[123,202,162],[248,223,131],[255,248,203]])
LUT = np.stack([np.interp(np.linspace(0,7,256),np.arange(8),p) for p in PALETTE.T],1).astype('uint8')


def font(size,bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/segoeui'+('b' if bold else '')+'.ttf',size)


def spectrogram(x,times,reduce=False):
    ix = np.rint(times*FS).astype(int)
    a = np.pad(x,320)[ix[:,None]+np.arange(640)]
    a -= a.mean(1,keepdims=True)
    spec = abs(np.fft.rfft(a*np.hanning(640),1024))
    if reduce:
        f,t = track(x)
        hz = np.interp(times,t,f)
        inv = abs(np.fft.rfft(tract(a,np.maximum(hz,80)),1024))
        spec *= inv
    db = 20*np.log10(spec[:,:257]+1.e-12)
    return (db-db.max()).T[::-1]


def colors(a):
    return Image.fromarray(LUT[np.rint(255*((a+60)/60).clip(0,1)).astype(int)])


def example():
    df = pd.read_csv(DEST/'readings.csv').query('path==0')
    def pair(name,suffix):
        v = pd.read_csv(DEST/f'frames-miss-{name}.csv')
        return v[['speaker','frame','ref_speaker','ref_frame','distance']].rename(
            columns={c:c+suffix for c in ['ref_speaker','ref_frame','distance']})
    z = pair('hit','_a').merge(pair('near_medium','_b'),on=['speaker','frame'])
    z = z.sort_values('distance_a') if len(z) else z
    out = []
    for r in z.itertuples():
        ids = [r.ref_speaker_a,r.speaker,r.ref_speaker_b]
        if list(df.loc[ids[:2],'ref'])!=[3.,3.]:
            continue
        if not df.loc[ids[:2],'stable_light'].all():
            continue
        if df.loc[ids[-1],'agreement']>=3:
            continue
        points = []
        for i,k in zip(ids,[r.ref_frame_a,r.frame,r.ref_frame_b]):
            rec = read(i,0)
            vector = dict(zip(FIELDS,rec['features'][k]))
            if not (.30<vector['time']<rec['seconds']-.30):
                break
            info = df.loc[i]
            points.append(dict(number=i,frame=k,ref=info.ref,score=info.score,**vector))
        if len(points)==3:
            out.append((r.distance_a+r.distance_b,points))
    assert out,'No jointly matched example'
    selected = min(out,key=lambda a:a[0])[1]
    result = pd.DataFrame(selected)
    result.to_csv(DEST/'example.csv',index=False)
    return result


def preview():
    df = example()
    print(df[['number','ref','score','time','f0','f1','f2','f3','level','corrected12']].round(2).to_string(index=False))
    page = Image.new('RGB',(1490,1120),'#f4f7f7')
    d = ImageDraw.Draw(page)
    def title(x,y,value,size=20,color=INK,bold=False,anchor='lt'):
        d.text((x,y),value,font=font(size,bold),fill=color,anchor=anchor)
    title(48,34,'TIMBRATUNE    /    LIGHT VOICE STUDY    /    0.4.6',17,'#00675e',True)
    title(46,68,'The same listener rating can lead to different readings',38,INK,True)
    title(48,129,'Three separate voices. The center tick marks a frame matched on pitch, three resonance peaks and relative level.',21,SUB)
    headers = ['Light, detected','Light, missed','Medium, near light']
    tags = ['#00675e','#a64221','#3851a0']
    for j,row in enumerate(df.itertuples()):
        x0 = 112+j*455
        title(x0,185,headers[j],26,tags[j],True)
        title(x0,225,f'Listeners {row.ref:.2f}    ·    Model {row.score:.3f}',20)
        title(x0,256,f'R{row.number+1:03d}    ·    {row.f0:.0f} Hz at {row.time:.2f} s',18,SUB)
        v = next(waves(row.number))
        times = row.time+np.linspace(-.25,.25,410)
        for k,signal in enumerate([v,render(v,'fixed160'),v]):
            top = 342+k*231
            im = colors(spectrogram(signal,times,k==2)).resize((426,162),Image.Resampling.BILINEAR)
            page.paste(im,(x0,top))
            cx = x0+213
            d.polygon([(cx-6,top-9),(cx+6,top-9),(cx,top-1)],fill=tags[j])
            if not j:
                title(112,top-37,['Original speech','Resynthesized at 160 Hz','After LPC inverse filtering'][k],19,INK,True)
                for f in [0,2,4]:
                    title(99,top+162-40.5*f,f'{f} kHz',16,SUB,False,'rm')
            for offset,label in [(0,'−250 ms'),(213,'0'),(426,'+250 ms')]:
                title(x0+offset,top+170,label,15,SUB,False,{0:'lt',213:'mt',426:'rt'}[offset])
    page.paste(colors(np.linspace(-60,0,320)[None,:]).resize((320,16)),(112,1024))
    title(112,1050,'−60 dB',16,SUB)
    title(432,1050,'0 dB',16,SUB,False,'rt')
    title(473,1023,'Color is relative to each panel’s strongest frequency bin. Time runs left to right.',18,SUB)
    title(473,1054,'Only the center frames are matched. The surrounding words and vowels differ.',18,SUB)
    page.save(DEST/'triplet.png')


def atlas(i):
    dest = DEST/'atlas'/f'{i}.png'
    if dest.exists():
        return i
    orig,sim = list(waves(i))
    sec = len(orig)/FS
    times = np.linspace(.02,sec-.02,680)
    image = Image.new('RGB',(1360,514))
    for j,x in enumerate([orig,sim,render(orig,'fixed160'),orig]):
        im = colors(spectrogram(x,times,j==3))
        image.paste(im,(680*(j%2),257*(j//2)))
    image.save(dest)
    return i


def run():
    preview()
    (DEST/'atlas').mkdir(exist_ok=True)
    df = pd.read_csv(DEST/'readings.csv')
    cases = df[(df.path==0)&((df.ref<4)|df['false'])]
    with ProcessPoolExecutor(3) as pool:
        print(len(list(pool.map(atlas,cases.number))),'spectrogram sheets')


if __name__=='__main__':
    run()
