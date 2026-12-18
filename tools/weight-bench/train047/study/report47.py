"""Build the standalone local 0.4.6 diagnostic report. Figures are measured from the prepared recordings."""
from html import escape
from pathlib import Path
import numpy as np
import pandas as pd
from cohorts47 import read,S,GROUPS
from plates47 import KEYS,LABEL

ALL = GROUPS+['near_heavy']
NOTES = {
'R003':'Only two stable frames in the first measurement. Treat the spectral summary as insufficient.',
'R005':'Three light votes. Almost identical corrected gap to matched medium frames. Compare R119 with identical votes.',
'R013':'One light vote and two neutral votes. The simulated microphone moves the estimate across 3.4.',
'R017':'Pitch is high for a miss. The cue stays around 7 dB in both halves. The model can miss a high voice too.',
'R019':'Three votes of 3 and a 6. The mean is 3.75. Pitch tracking is less consistent here. A useful disagreement control.',
'R024':'Three light votes and a 6. The last vote lifts the mean from 2.67 to 3.50. Strong H1 persists in both halves of this longer clip.',
'R029':'Three neutral votes and one light vote. Just 0.032 beyond the boundary. The simulated microphone reverses the crossing.',
'R031':'A large error at low pitch. Three light votes and a strong first harmonic. Both model branches miss the light direction.',
'R035':'Both branches lean light, especially the acoustic branch. Its two light and two neutral votes make the direction ambiguous.',
'R047':'Weak first harmonic across both halves, including tracker agreement frames. Compare R054 and R056 with the same four votes.',
'R052':'Lowest listener mean. The reading still lands barely on the light side, then crosses on the simulated microphone.',
'R054':'The longest miss. Strong first harmonic across both halves. Compare R068 for duration and R047 and R056 for the votes.',
'R056':'The second harmonic often sits near the first resonance. The simulated microphone lifts the corrected gap by about 4 dB.',
'R068':'The longest light-side recording. Strong first harmonic despite divided votes. Compare R054.',
'R072':'Three light votes, with a large miss and relatively little stable speech. The dense measurement also shows a strong first harmonic.',
'R080':'Several large downward spikes. Pitch trackers disagree by about an octave on some of them. The median is more stable.',
'R084':'A detection just 0.007 inside the boundary. Four of ten saved estimates crossed the boundary.',
'R092':'Three light votes and a higher pitch, yet both the original and the simulated version land in medium.',
'R098':'Three light votes, moderate contrast and a consistent pitch track. Both branches miss by more than half a point.',
'R102':'Only 0.0013 above 3.4. The vote spread and model variation dwarf the crossing.',
'R106':'All eight extreme dips with a nearby first-pass frame coincide with about an octave of pitch disagreement.',
'R119':'The same votes as R005. Both clips have similar pitch at their matched center, while the overall estimates differ by 0.64.',
}


def linked(code):
    return f'<a class="code" href="#{code}">{code}</a>'


def table(head,rows):
    th = ''.join(f'<th scope="col">{c}</th>' for c in head)
    def row(cells):
        return '<tr><th scope="row">'+str(cells[0])+'</th>'+''.join(f'<td>{x}</td>' for x in cells[1:])+'</tr>'
    return '<div class="scroll"><table><thead><tr>'+th+'</tr></thead><tbody>'+''.join(map(row,rows))+'</tbody></table></div>'


def legend():
    return ''.join(f'<a href="{t}.png" style="color:{KEYS[t]}">● {LABEL[t]}</a>' for t in GROUPS)


def graph(data):
    # Listeners on vertical rows and estimates across columns. Both axes run from heavy to light.
    out = ['<svg viewBox="0 0 760 504" role="img" aria-label="All 130 listener means by model score">'
           '<title>One point per recording. Model on the horizontal axis, listeners on the vertical.</title>']
    x = lambda v:94+(7-v)*105
    y = lambda v:42+(7-v)*65
    for v in range(1,8):
        out.append(f'<path d="M94 {y(v)}H724M{x(v)} 42V432" stroke="#e0e6eb" fill="none"/>'
                   f'<text x="77" y="{y(v)+5}" text-anchor="end">{v}</text>'
                   f'<text x="{x(v)}" y="458" text-anchor="middle">{v}</text>')
    out.append('<text x="94" y="20">Heavier</text><text x="724" y="484" text-anchor="end">Lighter</text>'
               '<text x="409" y="486" text-anchor="middle">0.4.6 estimate</text>'
               '<text transform="translate(30 235) rotate(-90)" text-anchor="middle">Listener mean</text>'
               '<path d="M94 42L724 432" stroke="#5b7683" stroke-width="2" stroke-dasharray="6 6" fill="none"/>')
    for v,g in data.groupby('ref'):
        if len(g)>=4:
            lo,m,hi = g.score.quantile([.25,.5,.75])
            out.append(f'<path d="M{x(lo)} {y(v)}H{x(hi)}" stroke="#d4dee2" stroke-width="12"/>'
                       f'<path d="M{x(m)} {y(v)-7}v14" stroke="#233d4d" stroke-width="2.5"/>')
    for r in data.sort_values('cohort',ascending=False).itertuples():
        color = KEYS.get(r.cohort,'#788d99')
        focus = r.cohort in ALL
        point = (f'<circle cx="{x(r.score):.2f}" cy="{y(r.ref):.2f}" r="{5.3 if focus else 4}" fill="{color}" '
                 f'fill-opacity="{.87 if focus else .6}" stroke="white" stroke-width=".8">'
                 f'<title>{r.code} · votes {r.votes} · mean {r.ref:.2f} · model {r.score:.3f}</title></circle>')
        out.append(f'<a href="#{r.code}">{point}</a>' if focus else point)
    return ''.join(out)+'</svg>'


def overview(a,b):
    rows = []
    for t in GROUPS:
        g,h = a[a.cohort==t],b[b.cohort==t]
        rows.append([f'<a style="color:{KEYS[t]}" href="{t}.png">{LABEL[t]}</a>',len(g),f'{g.ref.median():.2f}',
               f'{g.score.median():.3f}',f'{h.score.median():.3f}',f'{g.pitch.median():.0f}',f'{g.h12.median():.2f}',
               f'<b>{g.corrected12.median():.2f}</b>',f'{g.core_corrected.median():.2f}',f'{g.h1rel.median():+.2f}'])
    return table(['Listener → model','n','Mean vote','0.4.6','Sim. mic','Hz','Raw gap','Corrected','Interior','H1 / RMS'],rows)


def comparison():
    d = read('matching')
    take = d[(d.metric=='corrected12')&(d.subset=='default')]
    words = dict(detected='Detected',missed='Missed',nearby='Nearby',false_light='False light',extreme='Overly light',
                 all_nearby='All nearby')
    rows = []
    for p in take.itertuples():
        if p.left not in words or p.right not in words or p.right in ['missed','false_light']:
            continue
        def value(k):
            return d[(d.left==p.left)&(d.right==p.right)&(d.subset=='default')&(d.metric==k)].delta.item()
        rows.append([f'{words[p.left]} − {words[p.right]}',f'{p.n} vs {p.m}',p.pairs,f'{value("h12"):+.2f}',
                     f'<b>{p.delta:+.2f}</b>',f'{value("h1rel"):+.2f}',f'{value("hf_ratio"):+.2f}',f'{p.positive}/{p.n}'])
    return table(['First group − second','Speakers','Pairs','Raw gap','Corrected','H1 / RMS','High band','Positive gap Δ'],rows)


def atlas(a,b):
    scores = read('estimates').query("method=='score' and path==0").set_index('code')
    matches = read('individual-matches')
    effects = read('effects').set_index('code')
    options,panels,links = [],[],[]
    fmt = lambda x,places=2: f'{x:.{places}f}' if np.isfinite(x) else '—'
    for tag in ALL:
        g = a[a.cohort==tag].sort_values('corrected12',ascending=False)
        options.append(f'<optgroup label="{LABEL[tag]}">')
        links.append(f'<p><a href="{tag}.png" style="color:{KEYS[tag]}"><b>{LABEL[tag]} ({len(g)})</b></a> &nbsp; ')
        for r in g.itertuples():
            z = b.iloc[r.number]
            v = scores.loc[r.code]
            e = effects.loc[r.code]
            links.append(linked(r.code)+' ')
            options.append(f'<option value="{r.code}">{r.code} · {r.ref:.2f} → {r.score:.3f}</option>')
            path = f'../../weight046/light-study/atlas/{r.number}.png'
            assert (S/path).is_file()
            def metrics(row,name):
                return [name,fmt(row.score,3),fmt(row.acoustic),fmt(row.harmonic),fmt(row.pitch,0),fmt(row.h12),
                         fmt(row.corrected12),fmt(row.h1rel),fmt(row.core_corrected),fmt(row.verified12)]
            stats = table(['Signal','Model','Acoustic','Harmonic','Hz','Raw gap','Corrected','H1 / RMS','Interior','F0 agreed'],
                          [metrics(r,'Original'),metrics(z,'Sim. mic')])
            controls = []
            for t in ['nearby','detected']:
                m = matches[(matches.number==r.number)&(matches.right==t)&(matches.left==tag)]
                if len(m):
                    q = m.iloc[0]
                    controls.append(f'Against {q.other_n} {LABEL[t].lower()} voices, the corrected gap differs by '
                          f'{q.corrected12:+.2f} dB over {q.n} matched frames.')
            note = escape(NOTES.get(r.code,''))
            panels.append(f"""<article class="reader" id="{r.code}" hidden>
<h3 style="color:{KEYS[tag]}">{r.code} &nbsp; {LABEL[tag]} &nbsp; · &nbsp; {r.seconds:.2f} s</h3>
<p>Votes <b>{r.votes}</b> &nbsp; Mean <b>{r.ref:.2f}</b> &nbsp; Model <b>{r.score:.3f}</b>
&nbsp; Difference <b>{r.error:+.3f}</b> &nbsp; Removing one vote gives <b>{r.drop_min:.2f}–{r.drop_max:.2f}</b></p>
<p>{note}</p>{stats}
<p class="small">{int(r.frames)} stable frames. The two pitch methods agree on {r.agree_f0:.0%} under the periodicity check.
First and second half gaps are {fmt(r.earlier_12)} and {fmt(r.later_12)} dB.
{r.core_n} interior samples on the 10 ms grid. A dash means insufficient support. {' '.join(controls)}</p>
<a href="{path}"><img loading="lazy" src="{path}" alt="{r.code} original and modified spectrograms"></a>
<p class="small">Upper left shows the original. Upper right adds the simulated microphone. Lower left fixes pitch at 160 Hz, lower right reduces resonance by inverse filtering.
Each spans {r.seconds:.2f} seconds left to right and 0–4 kHz bottom to top. Each has a separate 60 dB color scale.</p>
<p>The ten saved estimates span <b>{v.low:.3f}–{v.high:.3f}</b>. Of these, {int(v.light)} fall below 3.4.
The same recording falls below 3.4 in {int(e.rooms_light_count)}/10 rooms and {int(e.angles_light_count)}/18 microphone positions.
These counts measure sensitivity, never the probability of being right.</p>
<p class="small">With the same resynthesis procedure, unchanged pitch gives {r.probe_world:.3f}, −3 semitones gives {r.probe_pitch_down:.3f}
and +3 gives {r.probe_pitch_up:.3f}. The fixed 160 Hz version gives {r.probe_fixed160:.3f}. Compare changes to the resynthesized baseline.</p>
</article>""")
        links.append('</p>')
        options.append('</optgroup>')
    return ''.join(options),''.join(panels),''.join(links)


def main():
    d = read('readers')
    a,b = [d[d.path==k].reset_index(drop=True) for k in [0,1]]
    selects,panels,links = atlas(a,b)
    template = Path(__file__).with_name('study.html').read_text(encoding='utf-8')
    parts = dict(ORIGINAL=graph(a),SIMULATED=graph(b),LEGEND=legend(),GROUPS=overview(a,b),MATCH= comparison(),
                 OPTIONS=selects,PANELS=panels,LINKS=links)
    for k,value in parts.items():
        template = template.replace('@@'+k+'@@',value)
    assert '@@' not in template
    (S/'index.html').write_text(template,encoding='utf-8')
    print(S/'index.html')


if __name__=='__main__':
    main()
