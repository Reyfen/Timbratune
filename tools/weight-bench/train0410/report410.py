"""One self-contained, private HTML report. All plots use continuous scores or changes."""
from html import escape
import numpy as np
import pandas as pd
from protect410 import ROOT,cache,read,GUARD,FIRST
from drift410 import HALF,CENTER,BOTH

NAMES = {'adjusted':'0.4.9 adjusted','unguarded':'No protection',FIRST:'Soft protection',
         GUARD:'Light protected',HALF:'Protected + mic ×½','mic-1':'Protected + mic ×1',
         CENTER:'Protect to midpoint',BOTH:'Midpoint + mic ×½'}
REL = {'adjusted':'0.4.9 difference','relative':'Attempt tracker','half':'Tracker + ½ pitch',
       'full':'Tracker + full pitch','openPair':'Tracker + phase correction'}


def csv(key):
    return pd.read_csv(ROOT/(key+'.csv'))


def table(head,rows):
    def row(tag,contents):
        return '<tr>'+''.join(f'<{tag}>{escape(str(c))}</{tag}>' for c in contents)+'</tr>'
    return '<div class="scroll"><table><thead>'+row('th',head)+'</thead><tbody>'+''.join(
        row('td',r) for r in rows)+'</tbody></table></div>'


def stats(t,names,keys,head,counts=()):
    return table(['Method']+head,[[name]+[int(t.loc[k,h]) if h in counts else f'{t.loc[k,h]:.3f}'
                  for h in keys] for k,name in names.items()])


def cloud(p,y):
    # The axes have identical lengths. The band is clipped to the plotted domain.
    x = lambda a:40+48*(a-1)
    z = lambda a:304-48*(a-1)
    svg = ['<svg viewBox="0 0 350 350" role="img" aria-label="Model along x, listener mean up y">',
           '<path fill="#def3e9" d="M40 304V280L304 16H328V40L64 304Z"/>']
    for i in range(1,8):
        svg += [f'<path d="M{x(i)} 16V304M40 {z(i)}H328" stroke="#d4e0e5"/>',
                f'<text x="{x(i)}" y="320">{i}</text><text x="26" y="{z(i)+4}">{i}</text>']
    svg += ['<path d="M40 304L328 16" stroke="#268c7d"/>',
            '<text x="184" y="340">Model score →</text>',
            '<text transform="translate(11 160) rotate(-90)">Listener mean →</text>']
    for a,b in sorted(zip(p,y),key=lambda q:q[1]<3.4):
        color = '#b74215' if b<3.4 else '#185da0'
        svg.append(f'<circle cx="{x(a):.3f}" cy="{z(b):.3f}" r="3.3" fill="{color}" opacity=".60">'
                   f'<title>Model {a:.3f} · Listener {b:.2f} · Error {a-b:+.3f}</title></circle>')
    return ''.join(svg)+'</svg>'


def charts():
    scores = cache(ROOT/'heldout.npz')
    y = read('dev')['y']
    figures = []
    for key,label in NAMES.items():
        for i,path in enumerate(['Original','Virtual mic']):
            p = scores[key][:,i]
            mae = abs(p-y).mean()
            lm = abs(p[y<3.4]-y[y<3.4]).mean()
            figures.append(f'<figure data-model="{key}"><strong>{path}</strong>{cloud(p,y)}'
                           f'<figcaption>{label} · MAE {mae:.3f} · Light {lm:.3f}</figcaption></figure>')
    options = ''.join(f'<option value="{k}" {"selected" if k==BOTH else ""}>{v}</option>'
                      for k,v in NAMES.items())
    return f'<label>Estimate <select id="models">{options}</select></label><div class="grid">'+''.join(figures)+'</div>'


def stress_table():
    t = csv('stress').dropna()
    rows = []
    for group,label in [('VVD','Three teachers'),('DSFD','One demonstrator'),('devices','Four devices')]:
        frame = t[t.group==group]
        for kind,name in [('control','No shift'),('against','Make harder'),('with','Make easier')]:
            q = frame[frame.path==kind]
            rows.append([label,name,len(q),f'{q.st.mean():+.1f}',int((q.st>2).sum())]+[
                int((q[k]>0).sum()) for k in REL])
    return table(['Source','Edit','Pairs','Mean ΔST','ΔST > 2','0.4.9','Tracker','+ ½ pitch','+ full','+ phase'],rows)

STYLE = """
*{box-sizing:border-box}body{margin:0 auto;padding:24px 4vw 50px;max-width:1180px;background:#fcfcf9;color:#142f3e;font:16px/1.53 system-ui,sans-serif}
h1,h2{letter-spacing:-.03em;line-height:1.13}h1{font-size:clamp(34px,5vw,54px);max-width:800px}
h2{font-size:30px;margin:42px 0 16px}h3{margin:26px 0 6px}
nav,.eyebrow{font-weight:680;letter-spacing:.07em;color:#01665b;font-size:13px}
nav{display:flex;gap:14px;flex-wrap:wrap;letter-spacing:0;border-bottom:1px solid #cad7dc;padding:14px 0}
a{color:#165b8c;text-underline-offset:3px}
p{max-width:880px;margin:12px 0}.lead{font-size:20px;max-width:880px}
aside{background:#e5f3ed;padding:17px 22px;border-left:4px solid #118077;margin:16px 0}
.scroll{overflow-x:auto;border:1px solid #d6e0e1;border-radius:8px;margin:16px 0;background:white}
table{width:100%;border-spacing:0;font:14px/1.35 system-ui;font-variant-numeric:tabular-nums}
td,th{padding:10px 12px;text-align:right;white-space:nowrap}th:first-child,td:first-child{text-align:left;font-weight:600}
tr:nth-child(even){background:#f0f5f6}th{background:#173f54;color:white;font-weight:500}
figure{margin:0;text-align:center;padding:15px 3px;border:1px solid #d4e0e5;border-radius:10px;background:white}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(345px,100%),1fr));gap:15px;margin-top:12px}
svg{display:block;width:100%;max-width:465px;margin:auto}text{font-size:11px;text-anchor:middle;fill:#274755}
figcaption,small{font-size:14px;color:#425969}.light{color:#ac3e11}select{font:inherit;border:1px solid #79919c;border-radius:5px;background:white;padding:6px;color:inherit}
summary{cursor:pointer;color:#165b8c;font-weight:600}
"""


def render():
    t = csv('transfer').set_index('model')
    u = pd.concat([csv('follow'),csv('drift')]).set_index('name')
    tr = csv('tracking').set_index('model')
    equal = csv('equal').set_index('model')
    a = csv('intervals')
    flips = csv('reversals')
    ci = a[(a.model.isin([GUARD,HALF,CENTER,BOTH]))&a.metric.isin(['pitch3','pitch3Light','ears5','psola','micGap','mae','light','long'])]
    labels = dict(pitch3='Pitch ±3',pitch3Light='Pitch ±3 on light',ears5='WORLD ±5',psola='Praat ±3',
                  micGap='Real mic gap',mae='Overall error',light='Light error',long='Long error')
    intervals = table(['Estimate','Measure','People','Change','Low','High'],
        [[NAMES[r.model],labels[r.metric],r.n,f'{r.delta:+.4f}',f'{r.lo:+.4f}',f'{r.hi:+.4f}'] for r in ci.itertuples()])
    rev = table(['Estimate','All flips','Both gaps > 0.10','Both gaps > 0.25','Right on both','Of prior 94','Of hard 28'],
        [[name]+[int(flips[(flips.model==k)&(flips.subset=='all')&(flips.threshold==limit)].flip.iloc[0])
                 for limit in [0,.10,.25]]+[int(t.loc[k,'both']),
                 int(flips[(flips.model==k)&(flips.subset=='former')&(flips.threshold==0)].right.iloc[0]),
                 int(t.loc[k,'of28'])] for k,name in NAMES.items()])
    agr = csv('agreement')
    rows = agr[(agr.limit==0)&~agr.control]
    flags = table(['Source','Tested','Agree','Correct','Wrong','Wrong by margin alone','Right but skipped'],
                  [[r.group,r.n,r.issued,int(r.correct),int(r.wrong),int(r.marginWrong),int(r.skippedCorrect)]
                   for r in rows.itertuples()])
    out = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Weight under pitch changes · TimbraTune</title><style>{STYLE}</style>
<body><header><p class="eyebrow">TIMBRATUNE &nbsp; / &nbsp; 0.4.10 RESEARCH &nbsp; / &nbsp; OFFLINE</p>
<h1>When pitch changes, does weight follow?</h1>
<p class="lead">We reduced the movement caused by pitch edits while preserving scores already on the light side. The harder problem remains telling when a person actually changed weight.</p>
<nav><a href="#score">Absolute weight</a><a href="#channels">Microphones</a><a href="#change">Same speaker</a>
<a href="#pitch">Reversed pitch</a><a href="#limits">Uncertainty</a><a href="#sources">Data</a></nav></header>
<aside><b>Keep 0.4.9 adjusted as the comparison.</b> Use the protected estimate and the separate tracker for experiments only. No app update, relabeling or automatic calibration.</aside>
<h2 id="score">01 &nbsp; Protect light estimates</h2>
<p>125 speakers with four ratings each. Each speaker was held out in ten repeats of five folds. There are 16 light voices and 14 recordings of at least ten seconds. Just two meet both conditions. This panel has been used repeatedly for development.</p>
<p>Scores run from 1 light to 7 heavy. Each dot is one speaker. <b class="light">Orange</b> marks the 16 listener means below 3.4. Right of the diagonal means the model heard a heavier voice. The shaded band spans ±0.5 points. Hover for values.</p>
{charts()}
{stats(u,NAMES,['mae','light','bias','heavy','long','missed','falseLight','big'],
       ['MAE','Light MAE','Light bias','Heavy MAE','Long MAE','Miss /32','False /218','Error >1'],['missed','falseLight','big'])}
<p>Mean absolute error (MAE) combines original and simulated recordings. Positive light bias means too heavy. Miss and false-light counts use 3.4 for display. The fit uses continuous values. Heavy means at least 4.6.</p>
<p>Without protection, 13 of 17 correctly detected light readings moved heavier. The light protection at 3.4 blocks this entirely. Of 15 already missed, eight moved heavier by at most 0.040 and seven moved lighter. None crossed back into light. The gate can only see the baseline score.</p>
<p>The follow-up extends protection through the midpoint at 4.0. With half the microphone correction, 4 of the 32 listener-rated light readings moved lighter and 28 stayed put. None moved heavier. The average error rose for heavy voices and long recordings. This rule was designed after examining the misses, so these results need an independent test.</p>
<h3>Movement on the same take</h3>
{stats(t,NAMES,['pitch3','pitch3Light','ears5','psola','micDev','micGap','words','close','pops'],
       ['±3','Light ±3','±5','Praat ±3','Sim mic','Real mic','Words','Close','Pops'])}
<p>Lower movement is preferable if the intended weight stays the same. First two columns use WORLD on the development speakers. The next two are different pitch edits of the same 37 EARS speakers. Each compares to a zero-shift reconstruction. Changes in synthesis may themselves affect perceived weight. Words, close mic and plosive controls also use EARS.</p>
<details><summary>Paired 95% intervals for differences from 0.4.9</summary>{intervals}
<p>5,000 speaker resamples with both microphone paths kept together. Intervals describe sampling uncertainty conditional on this selection. They exclude model selection and listener disagreement.</p></details>
<h2 id="channels">02 &nbsp; Smaller mic gaps can still reverse rankings</h2>
<p>The mic variant adds a separately learned correction for changes under a simulated channel, before applying protection. The real mic gap uses 86 paired long VCTK readings. We also checked 307 published Thin comparisons spanning 79 of those speakers. They reuse speaker judgments from different speech. Thin is only a proxy. The same person appears in several comparisons.</p>
{rev}
<p>Flips count opposite orders across the mics. The two middle columns count flips where each mic separately had a gap above the stated size. These thresholds are diagnostic. We have no measured audibility threshold. Right on both requires agreement with the proxy twice.</p>
<p>The prior 94 are the cases 0.3.2 alone got right on mic 1. In 28 the thinner speaker was lower by over two semitones. Even with microphone correction, the new methods failed on those 28.</p>
<h2 id="change">03 &nbsp; Did the same person change weight?</h2>
<p>A separate estimator compares two recordings. It mixes the 0.4.9 difference equally with a learned change in 86 acoustic timing and phase features. Each teacher is tested with a fit trained on the other two. The 54 alternatives were compared on the same three teachers, so these results are exploratory.</p>
{stats(tr,REL,['native','sim','both','clear','tt','dsNative','dsSim'],
       ['VVD /12','Sim /12','Both /12','Both >0.10','Devices /32','DSFD /3','Sim /11'],
       ['native','sim','both','clear','tt','dsNative','dsSim'])}
<p>Each count shows correct intended direction. Both requires the original and virtual paths to be correct. The 12 teacher steps come from three people, two phrases and two weight changes each. On the six original pairs within two semitones, correct on both went from 3 to 5. All of the net increase in the both-path total came from teacher 1. The four devices repeat eight contrasts by one person. In DSFD, all three extra simulated wins came from the same sustained vowel. One of 12 simulated pairs had no usable periodic frames.</p>
<h3>Compare at equal response</h3>
<p>The tracker reduced the average teacher contrast from 0.391 to 0.230. This alone makes instability look smaller. Multiplying each change by the factor below restores the same mean response to deliberate teacher steps. The factors use all teacher results retrospectively and are excluded from inference.</p>
{stats(equal,REL,['factor','pitch','size','mic','ttGap','ttContrast','words','close','world','psola'],
       ['Factor','Pitch','Size','Mic','Device span','Device change','Words','Close','WORLD','Praat'])}
<p>Lower is preferable for unwanted movement. Device change is the mean intended contrast, so a collapse there is bad. The teacher mic improvement survives rescaling. Pitch and size are almost unchanged. Close-mic and Praat performance deteriorate.</p>
<h2 id="pitch">04 &nbsp; Make pitch point the other way</h2>
<p>None of the original deliberate comparisons had a heavier attempt more than two semitones higher. For the harder edit, lower the intended lighter recording by three semitones and raise the heavier one by three. Reverse that for the easier edit. Resynthesize the control without changing pitch. All use Praat overlap-add.</p>
{stress_table()}
<p>ΔST is measured pitch of the intended heavier attempt minus the lighter one, in semitones. Model columns count correct directions out of all pairs. These are repeated edits of the same examples. A change to the perceived weight after resynthesis is possible.</p>
<p>The full pitch term compensates for the tracker’s average response to pitch shifts on separate development speech. It rescues several reversed teacher examples while losing many ordinary device comparisons. The phase variant applies the unprotected phase correction only to the difference.</p>
<h2 id="limits">05 &nbsp; Can agreement identify safe feedback?</h2>
<p>Require the tracker and its full pitch correction to point the same way. On the original 32 device comparisons, the rule discards 11 right answers and keeps all three mistakes. These estimators share inputs and can fail together.</p>
<details><summary>Agreement and errors at equal coverage</summary>{flags}
<p>Margin alone keeps the same number of comparisons with the largest absolute tracker change in each row. Opposed is the subset of the harder edit above two semitones. Rows overlap.</p></details>
<p>There is no calibrated confidence percentage here. A missing comparison or a tiny difference is insufficient evidence to give a direction.</p>
<h2 id="sources">06 &nbsp; What the recordings can establish</h2>
<p><a href="https://berkeley-speech-group.github.io/VersatileVoiceDataset/">VVD</a> supplies short demonstrations by three teachers.
<a href="https://berkeley-speech-group.github.io/DisentangledSourceFilterDataset/">DSFD</a> adds 12 publicly linked examples, 1.41–3.20 seconds each. One teacher repeats a vowel and two sentences, including a direct low versus high weight contrast. The <a href="https://www.isca-archive.org/interspeech_2025/netzorg25_interspeech.pdf">full study</a> describes 45 minutes across 25 configurations. Only the examples were tested. Identities across the two sources may overlap.</p>
<p><a href="https://zenodo.org/records/10524873">Aalto AVID</a> covers longer speech. We tested 200 matched paragraphs, 22–61 seconds each, from 50 speakers at four effort levels. The tracker followed increasing effort on both mic paths for 152 of 300 pairings, up from 117. For 31 pairs with a large change in electroglottographic contact at a 35% threshold, agreement rose from 3 to 10 on both paths. Neither effort nor contact establishes perceived weight.</p>
<p>The <a href="https://selenearchive.github.io/">Selene archive</a> has targeted teaching examples including <a href="https://clyp.it/1xsaw5bc">static-pitch weight increases</a> and <a href="https://clyp.it/q40drixj">light weight at low pitch</a>. They remain leads for review. No external weight labels were inferred from them.</p>
<p><a href="../validation049/disagreements/index.html">Previous 94-pair study</a> · <a href="deliberate.csv">Attempt details</a> · <a href="stress.csv">Edited pairs</a> · <a href="intervals.csv">Intervals</a> · <a href="tracking.csv">All tracking metrics</a></p>
<script>
const picker = document.getElementById('models')
function change() {{
  document.querySelectorAll('figure').forEach(f => f.hidden = f.dataset.model !== picker.value)
}}
picker.addEventListener('change',change)
change()
</script></body></html>"""
    (ROOT/'index.html').write_text(out,encoding='utf-8')
    print('Wrote',len(out),'characters')


if __name__=='__main__':
    render()
