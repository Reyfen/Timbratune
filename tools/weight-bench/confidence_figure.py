"""Render the four measured distributions as a portable scientific figure."""
import csv
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE=Path(__file__).parent
INK="#122D38"
MUTED="#4B6570"
PAPER="#F3F6F7"
GRID="#DAE4E7"
COLORS={"release":"#2A61A7","matched":"#007A69"}
W,H=1640,1220
S=2
im=Image.new("RGB",(W*S,H*S),PAPER)
draw=ImageDraw.Draw(im)
fonts={}


def txt(x,y,text,size=22,fill=INK,bold=False,anchor="la"):
    if (size,bold) not in fonts:
        name="segoeuib.ttf" if bold else "segoeui.ttf"
        fonts[size,bold]=ImageFont.truetype(str(Path("C:/Windows/Fonts")/name),size*S)
    draw.text((int(S*x),int(S*y)),text,fill=fill,font=fonts[size,bold],anchor=anchor)


def line(x,y,end,color=GRID):
    draw.line((S*x,S*y,S*end,S*y),fill=color,width=2)


def data(path):
    with open(HERE/path,encoding="utf-8",newline="") as src:
        return list(csv.DictReader(src))


def make(accuracy=False):
    draw.rectangle((0,0,W*S,H*S),fill=PAPER)
    d=data("confidence-groups.csv")
    summaries=data("confidence-summary.csv")
    if accuracy:
        txt(56,28,"Which performance sounded heavier to listeners?",42,INK,True)
        txt(57,92,"132 recordings per panel    /    22 singers    /    324 non-tied comparisons within singers    /    15 listeners",24,MUTED)
    else:
        txt(56,28,"How often did the comparison point the same way?",42,INK,True)
        txt(57,92,"480 comparisons per panel    /    6 attempts by one reader    /    4 microphones    /    8 four-second sections",24,MUTED)
    scenarios=[
        ("fixed","Fixed microphone","7 other sections on the same input"),
        ("other","Different real microphones","7 other sections × 3 other inputs")]
    if accuracy:
        scenarios=[("clean","Original audio","Unaltered reference recordings"),
                   ("medium","Simulated microphone","Coloration, proximity, reflection and 20 dB SNR")]
    for col,(mode,title,subtitle) in enumerate(scenarios):
        x=53+col*782
        txt(x+4,156,title,31,INK,True)
        txt(x+4,199,subtitle,22,MUTED)
        for row,(method,label) in enumerate([("release","0.3.2"),("matched","Combined" if accuracy else "Prototype")]):
            y=250+row*418
            ink=COLORS[method]
            draw.rounded_rectangle((x*S,y*S,(x+749)*S,(y+396)*S),radius=18*S,fill="#FFFFFF")
            if accuracy:
                key="hybrid" if row else "release"
                r=next(t for t in data(f"hybrid-distribution-{mode}.csv") if t["method"]==key)
                u=next(t for t in data(f"hybrid-{mode}.csv") if t["method"]==key)
                values=[int(r[f"band{j}"]) for j in range(5)]
                stat=f"Correct {float(u['accuracy']):.1f}%     95% interval {float(u['low']):.1f}–{float(u['high']):.1f}%"
                caption="Mean absolute error in the rating difference"
                err=f"{float(u['mae']):.3f} points"
            else:
                filt=lambda r: r["condition"]==mode and r["method"]==method
                values=[int(r["count"]) for r in d if filt(r)]
                u=next(r for r in summaries if filt(r) and r["subset"]=="all")
                stat=f"Mean {float(u['average']):.1f}%     Median {float(u['median']):.1f}%"
                caption="Gap drift (95th percentile)    /    Lower is steadier"
                err=f"{float(u['abs_delta_p95']):.2f} dB"
            assert len(values)==5 and sum(values)==(132 if accuracy else 480)
            txt(x+24,y+17,label,28,ink,True)
            txt(x+721,y+22,stat,22,INK,False,"ra")
            zero=y+284
            scale=3.8 if accuracy else .51
            for tick in (range(0,51,10) if accuracy else range(0,401,100)):
                yy=zero-tick*scale
                line(x+70,yy,x+720)
                txt(x+57,yy,f"{tick}",18,MUTED,False,"rm")
            for j,n in enumerate(values):
                cx=x+135+130*j
                top=zero-n*scale
                if n:
                    draw.rectangle(((cx-43)*S,top*S,(cx+43)*S,zero*S),fill=ink)
                txt(cx,top-5,str(n),24,INK,True,"mb")
                txt(cx,zero+12,["0–<20","20–<40","40–<60","60–<80","80–100"][j],20,MUTED,False,"ma")
            line(x+24,y+336,x+724)
            txt(x+25,y+349,caption,21,MUTED)
            txt(x+722,y+346,err,24,INK,True,"ra")
    if accuracy:
        txt(57,1100,"0%    Every ordering wrong       →       100%    Every ordering correct                  Bar height    Number of recordings",23,INK,True)
        txt(57,1148,"Each file is compared with the same singer’s other songs. Both conditions use the ratings for the originals.",23,MUTED)
    else:
        txt(57,1100,"0%    Always reversed       →       100%    Always repeated                  Bar height    Number of comparisons",23,INK,True)
        txt(57,1148,"Repeatability measures agreement across repeats. A consistent result can still disagree with listeners.",23,MUTED)
    stem="accuracy" if accuracy else "confidence"
    im.resize((W,H),Image.Resampling.LANCZOS).save(HERE/f"{stem}-distributions.png")


if __name__=="__main__":
    make()
    if (HERE/"hybrid-medium.csv").exists():
        make(True)
