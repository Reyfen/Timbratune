"""Generate a private, local HTML review of all 94 release-only wins."""
import re
import numpy as np
import pandas as pd
from audit049 import BLEND,NO_RELEASE,ROOT

STYLE = """
*{box-sizing:border-box}body{margin:0 auto;padding:32px 4vw 70px;background:#f6f7f5;color:#142c3d;max-width:1300px;font:16px/1.53 Segoe UI, sans-serif}
h1,h2,h3,p{margin:0 0 12px}h1{font-size:clamp(28px,4vw,47px);line-height:1.13;letter-spacing:-.03em}
h2{font-size:24px;line-height:1.25}h3{font-size:17px}p{max-width:86ch}b,strong{font-weight:650}
small,footer,.sub{color:#4a6170;font-size:14px}a{color:#02695d;text-underline-offset:3px}
section,article{padding:24px;background:white;border:1px solid #dfe7e7;border-radius:12px;margin:18px 0}
.grid,.stats{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr))}
.stats{grid-template-columns:repeat(auto-fit,minmax(170px,1fr));margin:22px 0}
.grid article{margin:0} .stats div{padding:15px 18px;background:#143446;color:#eff9fc;border-radius:10px;font-size:14px}
.stats b{display:block;color:#9be2ce;font-size:29px;font-variant-numeric:tabular-nums}
nav{display:flex;flex-wrap:wrap;gap:14px;font-size:14px;margin:12px 0 22px}
header{margin:0 auto 15px}.eyebrow{letter-spacing:.14em;font-size:12px;font-weight:bold;color:#066653;margin-bottom:12px}
.scroll{overflow:auto;max-height:620px}table{width:100%;border-collapse:separate;border-spacing:0;font:14px/1.4 Segoe UI, sans-serif;font-variant-numeric:tabular-nums}
th,td{text-align:right;border-bottom:1px solid #dae4e4;padding:9px 10px;white-space:nowrap}th:first-child,td:first-child{text-align:left}
th{position:sticky;top:0;background:#eff4f5;z-index:1;font-size:13px}tr:hover td{background:#e8f4f0}
tr:first-child td{font-weight:600}.note{border-left:4px solid #10846e;padding:12px 18px;background:#ecf7f3;margin:14px 0}
svg{display:block;width:100%;height:auto}svg text{font:13px Segoe UI,sans-serif;fill:#415565}
circle:hover{stroke:#13272b;stroke-width:2}details summary{cursor:pointer;font-weight:600;padding:8px 0}
.tools{display:flex;gap:10px;align-items:center;margin:15px 0;flex-wrap:wrap}
select,input{font:inherit;padding:7px 10px;border:1px solid #9aafb3;border-radius:6px;max-width:100%;color:#183948;background:white}
audio{max-width:100%;height:34px} .clip{margin:10px 0 20px} .clips{display:flex;gap:14px;flex-wrap:wrap}
.good{color:#006653}.bad{color:#ac411e} .tag{font-weight:650;font-size:13px;letter-spacing:.06em}
@media(max-width:600px){section,article{padding:14px}.stats{grid-template-columns:1fr 1fr}.stats div{padding:12px}}
"""


def chart(cases,key,title,unit,limit):
    x = lambda v:45+(v+5)*296/12
    y = lambda v:131-100*v/limit
    w = x(7)-x(2)
    s = f'<div><h3>{title}</h3><svg viewBox="0 0 360 294" role="img" aria-label="{title}, {unit}">'
    s += f'<rect x="{x(2)}" y="24" width="{w}" height="214" fill="#fff1e8"/>'
    for k in [-limit,-limit/2,0,limit/2,limit]:
        color = '#244958' if k==0 else '#d9e3e5'
        s += f'<path d="M45 {y(k)}H341" stroke="{color}"/><text x="37" y="{y(k)+4}" text-anchor="end">{k:g}</text>'
    for k in [-4,-2,0,2,4,6]:
        s += f'<text x="{x(k)}" y="253" text-anchor="middle">{k:+}</text>'
    s += f'<text x="45" y="16">{unit} · positive agrees</text><text x="192" y="280" text-anchor="middle">Pitch gap in semitones</text>'
    for _,r in cases.sort_values('priority').iterrows():
        a,b = r.st_mic1,r[key]
        assert abs(b)<=limit and -5<=a<=7
        color = '#b44b20' if a>2 else '#306490'
        stroke = '#0c342e' if r.priority else '#fff'
        size = 5 if r.priority else 3.9
        s += f'<circle cx="{x(a):.2f}" cy="{y(b):.2f}" r="{size}" fill="{color}" fill-opacity=".72" stroke="{stroke}" stroke-width="{2 if r.priority else .6}"><title>{r.left} / {r.right}  {a:+.2f} st  {b:+.3f} {unit}</title></circle>'
    return s+'</svg></div>'


def table(head,rows):
    return '<div class="scroll"><table><thead><tr>'+''.join(f'<th>{v}</th>' for v in head)+'</tr></thead><tbody>'+''.join(
        '<tr>'+''.join(f'<td>{v}</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>'


def explorer(t):
    chunks = []
    for _,p in t.sort_values(['priority','repeat_win','st_mic1'],ascending=False).iterrows():
        tags = ['all',p.pitch_group]
        if p.priority:
            tags.append('priority')
        if p.repeat_win:
            tags.append('repeat')
        if p.legacy_mic2<0:
            tags.append('lost')
        if p.trial_mic1>0 and p.trial_mic2>0:
            tags.append('rescued')
        def val(key):
            v = p[key]
            return f'<td class="{"good" if v>0 else "bad"}">{v:+.3f}</td>'
        fields = ''.join(val(f'{k}_mic{j}') for k in ['legacy','adjusted','trial'] for j in [1,2])
        chunks.append(f'<tr data-tags="{" ".join(tags)}"><td>{p.left} / {p.right}</td><td>{p.st_mic1:+.2f}</td>{fields}<td>{p.legacy_other_both}/{p.texts}</td><td>{p.adjusted_other_both}/{p.texts}</td></tr>')
    return """<div class="tools"><select id="group" aria-label="Filter pairs">
    <option value="all">All 94 pairs</option><option value="opposed">Pitch opposed</option><option value="near">Similar pitch</option><option value="aligned">Pitch aligned</option><option value="lost">Release lost on mic 2</option><option value="repeat">Release alone right twice</option><option value="priority">Five repeatable exceptions</option><option value="rescued">Hybrid right twice</option></select>
    <input id="query" placeholder="Find speaker" aria-label="Find speaker"><span id="n" aria-live="polite"></span></div>
    <div class="scroll"><table id="cases"><thead><tr><th>Left / right</th><th>Pitch gap</th><th>0.3.2 · 1</th><th>0.3.2 · 2</th><th>0.4.9 · 1</th><th>0.4.9 · 2</th><th>Hybrid · 1</th><th>Hybrid · 2</th><th>Other · 032</th><th>Other · 049</th></tr></thead><tbody>"""+''.join(chunks)+"""</tbody></table></div>
    <script>
    const group=document.getElementById('group'),query=document.getElementById('query')
    function filterRows(){
      let n=0
      for(const row of document.querySelectorAll('#cases tbody tr')){
        row.hidden=!(row.dataset.tags.split(' ').includes(group.value)&&row.cells[0].textContent.includes(query.value.trim().toLowerCase()))
        if(!row.hidden)n++
      }
      document.getElementById('n').textContent=n+' shown'
    }
    group.onchange=query.oninput=filterRows
    filterRows()
    </script>"""


def review(t):
    # Hide order and include matched controls. This is inspection, not a collected listener study.
    rng = np.random.default_rng(3289)
    rows = t[t.priority]
    avoid = set(rows.left)|set(rows.right)
    pool = t[(t.pitch_group=='opposed')&~t.left.isin(avoid)&~t.right.isin(avoid)&~t.legacy_only]
    pool = pool.iloc[rng.permutation(len(pool))]
    for _,p in pool.iterrows():
        if p.left not in avoid and p.right not in avoid:
            rows = pd.concat([rows,p.to_frame().T])
            avoid.update([p.left,p.right])
            if len(rows)==10:
                break
    assert len(rows)==10
    s = ''
    for i,(_,r) in enumerate(rows.iloc[rng.permutation(len(rows))].iterrows()):
        ids = rng.permutation([r.left,r.right])
        s += f'<details class="clip"><summary>Comparison {i+1:02d}</summary>'
        for mic in [1,2]:
            s += f'<p class="sub">Microphone {mic}</p><div class="clips">'
            for label,key in zip('AB',ids):
                url = f'../vctk/{key}_023_mic{mic}.flac'
                assert (ROOT/url).is_file()
                s += f'<div>{label} &nbsp;<audio controls preload="none" src="{url}"></audio></div>'
            s += '</div>'
        picked = 'AB'[list(ids).index(r.right)]
        s += f'<details><summary>Reveal the published order</summary><p>A is {ids[0]} and B is {ids[1]}. The Thin comparison selected {picked}. This is {"one of the five repeatable exceptions" if r.priority else "a control pair"}.</p></details></details>'
    return s


def run():
    def csv(name):
        return pd.read_csv(ROOT/(name+'.csv'))
    t = csv('review')
    cases = t[t.legacy_only]
    assert len(cases)==94
    s = csv('screen').set_index('model')
    direct = csv('direct').set_index(['subset','model'])
    dose = csv('dose')
    eq = csv('equalization')
    pitch = csv('pitch')
    edits = csv('interventions')
    op = cases.pitch_group=='opposed'
    assert len(edits)==len(t) and t.pair.equals(edits.pair)
    for k in ['mic1','mic2']:
        assert (edits.loc[cases.index[op],'centered_adjusted_'+k] >
                edits.loc[cases.index[op],'roundtrip_adjusted_'+k]).all()
    assert s.loc[BLEND,'both']==121 and s.loc[BLEND,'op28Both']==1
    assert (dose.flips.iloc[1:]>34).all()
    summary = []
    for key,label in [('adjusted','0.4.9'),('raw-0.1','10% raw blend'),('embedding-0-0.35','Learned release cue'),
                      (BLEND,'Two-output hybrid'),(NO_RELEASE,'Same, release cue removed'),
                      ('cancel-source-6-plain-0.5','Channel correction alone'),('pitch-0.2','Pitch adjustment alone')]:
        v = s.loc[key]
        summary.append([label,v.mic1,v.mic2,v.both,v.flips,f'{v.gap:.3f}',v.opposedBoth,v.winBoth,v.op28Both])
    summary.insert(0,['0.3.2',172,110,95,92,'1.514 dB',10,50,10])
    comp = table(['Method','Mic 1','Mic 2','Both','Flips ↓','Gap ↓','Of 102','Of 94','Of 28'],summary)
    direct_rows = []
    for name,key in [('0.3.2','release'),('0.4.9','adjusted'),('10% raw blend','raw-0.1'),
                     ('Two-output hybrid',BLEND),('Same, release cue removed',NO_RELEASE),
                     ('Channel correction alone','cancel-source-6-plain-0.5'),('Pitch adjustment alone','pitch-0.2')]:
        counts = [direct.loc[(k,key),'both'] for k in ['all','opposed','light-opposed','both-long']]
        more = ['—']*5 if key=='release' else [f'{s.loc[key,k]:.3f}' for k in ['mae','light','long','simulated','cost']]
        direct_rows.append([name,*counts,*more])
    direct_table = table(['Method','All / 3122','Opposed / 178','Light opposed / 77','Long / 40',
                          'Error ↓','Light ↓','Long ↓','Mic gap ↓','3× cost ↓'],direct_rows)
    pitch_table = table(['Audio','Both / 307','Flips ↓','Opposed / 102','Of 28','Mean margin¹','Mic gap ↓','Separation²'],
                        [[label,v.both,v.flips,v.opposed,v.op28,f'{v.opposed_margin:+.3f}',f'{v.gap:.3f}',f'{v.contrast:.3f}']
                         for label,v in zip(['Original','Rebuilt, pitch unchanged','Halfway to 160 Hz','Centered at 160 Hz'],
                                            pitch[pitch.model=='adjusted'].itertuples())])
    eq_table = table(['Filter on mic 1','Flips reproduced / 92','Extra flips','Lost wins / 44','Opposed / 18','Gap to mic 2 ↓'],
                     [[label,v.reproduced,v.extra,v.lost94,v.lost28,f'{v.mae:.3f} dB'] for label,v in zip(
                         ['No filter','Shared filter','Another speaker’s filter','Same speaker, other texts'],
                         eq[eq.direction=='forward'].itertuples())])
    dose_table = table(['Input or correction','Both / 307','Flips ↓','Of 28','Direct / 3122','Direct opposed / 178',
                        'Light error ↓','Overall error ↓','Mic gap¹ ↓'],
                       [[v.method,v.both,v.flips,v.op28,v.direct,v.directOpposed,f'{v.light:.3f}',f'{v.mae:.3f}',f'{v.sim:.3f}']
                        for v in dose.itertuples()])
    plots = ''.join(chart(cases,k,title,unit,limit) for k,title,unit,limit in [
        ('legacy_mic2','0.3.2','dB',7),('adjusted_mic2','0.4.9','points',2),('trial_mic2','Two-output hybrid','points',2)])
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>TimbraTune · The 94 disagreements</title><style>{STYLE}</style></head>
    <body><header><div class="eyebrow">TIMBRATUNE &nbsp; / &nbsp; VOCAL WEIGHT &nbsp; / &nbsp; OFFLINE STUDY</div>
    <h1>Where the old engine won</h1>
    <p>0.3.2 alone agreed with the published Thin order on 94 comparisons on the first microphone. Which wins survived a second microphone, a change of text and a controlled change of pitch?</p></header>
    <nav><a href="#mic">Microphone</a><a href="#pitch">Pitch</a><a href="#hybrids">Hybrids</a><a href="#direct">Direct ratings</a><a href="#listen">Listen blind</a><a href="#rows">All 94</a><a href="../index.html">Earlier validation</a></nav>
    <div class="stats"><div><b>50 / 94</b>Release still right on mic 2</div><div><b>28 / 94</b>Pitch opposed the judgment</div>
    <div><b>10 / 28</b>Release right on both mics</div><div><b>5 / 10</b>Also right on both for most other texts</div></div>
    <p class="note"><b>Retain the pitch-adjusted 0.4.9 estimate.</b> A hybrid can stabilize the score. The hybrid recovered one of the 28 on both microphones, while average error for directly rated light speech rose from 0.440 to 0.638 points.</p>
    <section><h2>All 94 on the second microphone</h2>
    <p>The right speaker was judged thinner. Above zero, the model agrees. Orange marks a thinner speaker more than two semitones lower on mic 1. Five outlined dots mark the repeatable exceptions. Hover for the speaker IDs.</p>
    <div class="grid">{plots}</div>
    <p class="sub">Each point represents one pair. Positive horizontal values mean the left speaker had higher pitch. The release uses dB and the newer estimates use weight points. Compare signs across scales. None of these judgments specifies a numerical distance.</p>
    <p>Of the 94, 47 were still unique wins for the release on mic 2. Three more were right for both engines. In the 28 opposed cases, 0.4.9 was wrong on both microphones every time, by over half a point on both in 20 cases. A single speaker occurred in nine of those 28 comparisons.</p>
    </section>
    <section id="mic"><h2>How much can microphone coloration explain?</h2>
    <p>For each of 86 paired recordings, estimate the frequency response difference using other sentences. Apply it to mic 1 and run the archived 0.3.2 engine again. A filter from other speech by the same person reproduces 61 of 92 reversals, alongside ten new ones.</p>
    {eq_table}
    <p class="sub">This diagnostic requires paired microphones on other speech. The estimate includes placement, room, speech and channel differences. It cannot identify the hardware response in isolation. The reverse experiment reproduced 60 reversals with eight extras.</p>
    <p>In the 18 lost opposed cases, the mean raw H1−A3 margin shifted by −6.25 dB. The three formant corrections recovered 1.57 dB, leaving a −4.68 dB change. Replacing the mean by the median retained 27 of the 28 mic 1 wins. A handful of unusual frames cannot explain the pattern by themselves.</p>
    <p>When the old margin exceeded 3 dB and agreed across both halves, the release kept its direction in 66/80 disagreements. It matched Thin on just 48/80. On mic 2, the corresponding counts were 46/50 and 17/50. A repeatable disagreement is a weak reason to override 0.4.9.</p></section>
    <section id="pitch"><h2>What changed when we moved pitch?</h2>
    <p>We rebuilt the same speech with WORLD. We kept each pitch contour and moved its voiced median on a log scale. Every one of the 28 moved toward the published order on both mics with full centering versus the matched reconstruction. Only seven crossed zero on both.</p>
    {pitch_table}
    <p class="sub">¹ Average signed mic 1 margin for the 28. ² Mean absolute separation over all 307 on mic 1. A smaller gap can follow from compressing scores. Reversals expose the cost. The resynthesis may also change perceived voice quality. Listeners did not rate the edits.</p>
    <details><summary>Compare the smaller corrections on both panels</summary>
    <p>Fraction adds a share of the centered minus reconstructed score to the original. Bounded caps that difference at ±0.4 points first. Agree also requires the centered release to support the shift and limits it to the size of that disagreement. Roundtrip is the reconstruction at the original pitch. Half moves the audio halfway. ¹ The final column measures the original versus simulated mic on the 125 readers.</p>{dose_table}</details></section>
    <section id="hybrids"><h2>Can the release contribute safely?</h2>
    <p>307 published Thin comparisons cover 79 speakers reading the same prompt for over ten seconds. Both counts a correct order on both microphones. Flips counts a changed order. Gap is the average absolute score movement across 86 long takes. The last three columns count correct orders on both mics in each subset.</p>
    {comp}
    <p class="note">The two-output hybrid gained 26 correct orders on both microphones and gave back 15. The net gain was 3.6 percentage points, with a speaker bootstrap interval from −5.2 to +12.3. The mic gap fell by 0.037 points, with an interval from −0.054 to −0.021.</p>
    <p>The hybrid combines 0.4.9 with a model that predicts listener weight and the remaining 0.3.2 signal after removing a pitch trend. It also weakens pitch influence and expands the score range. Removing the old cue improved the opposed count from 18 to 20. The old cue gets little credit for that gain.</p>
    <p class="sub">No candidate passed all predeclared microphone and ordering checks among 369 variants. They include doses and controls sharing fitted models. The hybrid shown here illustrates the tradeoff. It was chosen after inspection.</p></section>
    <section id="direct"><h2>Listeners rated the actual speech here</h2>
    <p>125 LibriTTS-VI readers, four judgments per file. We paired speakers at least one rating point apart. We averaged predictions only over rounds where both speakers were held out together. 3,122 of 3,533 eligible pairs shared a held-out fold, including 178 of 208 opposed pairs.</p>
    {direct_table}
    <p class="sub">The first four counts require agreement on both the original and the simulated input. The errors and 3× inward cost use all ten held-out rounds per person. Light includes 16 people. Only 14 recordings reach ten seconds, with three eligible long, pitch-opposed pairs. The release has no native 1–7 error scale.</p>
    <p>Even though the hybrid improved the opposed count, it dropped from 54 to 49 on the 77 light opposed pairs. Overall it gave back 155 direct comparisons and gained 61. The light error increase was +0.198 points, with a speaker interval from +0.137 to +0.266.</p>
    <p>On 740 separate long audiobook readers, the hybrid improved opposed brightness ordering from 32.8% to 45.8%. Brightness is another proxy. On eight 30-second takes across four devices the score range decreased from 0.515 to 0.492, but intended same-person orderings fell from 29/32 to 25/32. The intended heavy–light difference shrank from 0.88 to 0.32 points.</p></section>
    <section><h2>Comparing two attempts on one microphone</h2>
    <p>A separate experiment kept absolute scores unchanged. We added a bounded part of the change in 0.3.2 after compensating for pitch. This helped on one person’s six attempts but did worse on the three other demonstrators.</p>
    <div class="grid"><article><h3>Six attempts · four devices</h3><p>Intended order improved from 29/32 to 31/32. Seven of the eight contrasts held on all four devices, up from five. Average spread of the measured change fell from 0.637 to 0.604.</p></article>
    <article><h3>Independent controls</h3><p>The three demonstrators fell from 10/12 to 8/12 on originals and 8/12 to 6/12 on simulated mics. Across 37 EARS speakers, a change of text moved scores by 0.212 points versus 0.153. These controls have no direct listener weight ratings.</p></article></div>
    <p class="sub">Exploratory gain of 0.35. A gain of 0.20 gave 30/32, with a smaller spread of 0.577. The 32 comparisons reuse one person. No saved profile or physical microphone was used.</p></section>
    <section id="listen"><h2>Listen before revealing the order</h2>
    <p>Five repeatable exceptions are mixed with five other pitch-opposed pairs. A and B keep their order across microphones. Consider which sounds lighter, or whether the distinction is unclear. The files stay local. Playback is manual and no responses are stored.</p>
    {review(t)}</section>
    <section id="rows"><h2>Explore the 94</h2>
    <p>Positive values agree with the published Thin judgment. Columns 1 and 2 correspond to microphones. The final two columns show how often the order was correct on both microphones on other common texts. Those shorter texts are repeat checks only.</p>
    {explorer(cases)}</section>
    <footer><p>Exploratory offline comparison · No relabeling or application changes · 5,000 speaker resamples with shared endpoint weights · Intervals omit listener and model-selection uncertainty.</p>
    <nav><a href="review.csv">All comparisons</a><a href="screen.csv">All models</a><a href="direct.csv">Direct results</a><a href="uncertainty.csv">Intervals</a><a href="pitch.csv">Pitch</a><a href="dose.csv">Doses</a><a href="equalization.csv">Filters</a><a href="diagnostics.csv">Group details</a><a href="progress.csv">Same-person tracking</a></nav></footer>
    </body></html>"""
    assert html.count('data-tags=')==94 and html.count('<audio ')==40 and html.count('<circle ')==282
    for target in re.findall(r'(?:src|href)="([^"#]+)"',html):
        assert (ROOT/target).is_file()
    (ROOT/'index.html').write_text(html,encoding='utf-8')
    print(ROOT/'index.html')


if __name__=='__main__':
    run()
