"""Build the offline report. Speaker-level charts and votes stay in the local results folder."""
from html import escape
from pathlib import Path
import pandas as pd
from matrix46 import DEST, CSS, load

def read(name):
    return pd.read_csv(DEST/(name+'.csv'))


def table(head,rows):
    html = '<div class="scroll"><table><thead><tr>'
    html += ''.join(f'<th scope="col">{escape(str(k))}</th>' for k in head)+'</tr></thead><tbody>'
    for k,*row in rows:
        html += f'<tr><th scope="row">{escape(str(k))}</th>'
        html += ''.join(f'<td>{escape(str(x))}</td>' for x in row)+'</tr>'
    return html+'</tbody></table></div>'


def readings():
    g = read('groups')
    parts = []
    for path in [0,1]:
        a = g[g.mic==path].set_index('group')
        rows = []
        for tag,key in [('Readers','n'),('Listener average','ref'),('Model','score'),('Acoustic branch','acoustic'),
                ('Harmonic branch','harmonic'),('Pitch · Hz','pitch'),('Raw H1 − H2 · dB','h12'),
                ('Adjusted H1 − H2 · dB','corrected12'),('H1 relative to RMS · dB','h1rel'),
                ('Tilt · dB per octave','tilt'),('High / low energy · dB','hf_ratio'),
                ('Contact proxy','contact')]:
            values = a.loc[['hit','miss','near','near_medium'],key]
            spec = '.0f' if key=='n' else '.3f' if key in ['score','contact'] else '.2f'
            rows.append([tag]+[format(x,spec) for x in values])
        parts.append(table(['Median per group','Light, found','Light, missed','Near light','Near, called medium'],rows))
    return toggle('channel',parts)


def toggle(name,parts):
    return (f'<div class="choose"><button aria-pressed="true" onclick="show(this,0)">Original</button>'
            '<button aria-pressed="false" onclick="show(this,1)">Simulated microphone</button>'
            f'<div id="{name}-original">{parts[0]}</div><div id="{name}-mic" hidden>{parts[1]}</div></div>')


def profile(d,field):
    band = field=='spectrum'
    floor = dict(spectrum=-70,raw=-50,adjusted=-30)[field]
    x = lambda i:54+824*((i-.5)/80 if band else (i-1)/11)
    y = lambda n:20+210*n/floor
    svg = '<svg viewBox="0 0 912 276" role="img" aria-label="Median spectra across speakers">'
    for n in range(0,floor-1,-10):
        svg += (f'<text x="44" y="{y(n)+5}" text-anchor="end">{n}</text>'
                f'<path d="M54 {y(n)}h824" stroke="#d7e1e2"/>')
    for i in (range(0,81,16) if band else range(1,13)):
        label = f'{i//16} kHz' if band else f'H{i}'
        svg += f'<text x="{x(i+.5 if band else i)}" y="256" text-anchor="middle">{label}</text>'
    for key,color,style in [('near','#3851a0','3,5'),('hit','#00786a',''),('miss','#b8471e','9,4')]:
        v = d[(d.metric==field)&(d.group==key)].sort_values('bin')
        assert len(v)==(80 if band else 12)
        points = ' '.join(f'{x(r.bin):.2f},{y(r.median):.2f}' for r in v.itertuples())
        dash = f' stroke-dasharray="{style}"' if style else ''
        svg += f'<polyline points="{points}" stroke="{color}" stroke-width="3" stroke-linecap="round" fill="none"{dash}/>'
        for r in v.itertuples():
            svg += (f'<circle cx="{x(r.bin):.2f}" cy="{y(r.median):.2f}" r="{1.4 if band else 4}" fill="{color}">'
                    f'<title>{key} · {r.median:.2f} dB · middle half {r.low:.2f} to {r.high:.2f}</title></circle>')
    return svg+'</svg>'


def lines():
    data = read('profiles')
    out = []
    for j in [0,1]:
        plot = lambda k:profile(data[data.path==j],k)
        out.append('<h4>Harmonics relative to H1, after approximate resonance correction · dB</h4>'+plot('adjusted')+
            '<details><summary>Compare uncorrected harmonics and the frequency spectrum</summary>'
            '<h4>Harmonics relative to H1 · dB</h4>'+plot('raw')+
            '<h4>Spectral power relative to the strongest bin per frame · dB</h4>'+plot('spectrum')+'</details>')
    return toggle('spectra',out)


def gallery():
    df = read('readings')
    data = df[df.path==0]
    sim = df[df.path==1].set_index('number')
    votes = load()[0]
    choices,panels = [],[]
    cases = data[(data.ref<4)|data['false']].sort_values(['miss','hit','ref'],ascending=[False,False,True])
    for n,r in enumerate(cases.itertuples()):
        i = r.number
        name = 'Light, missed' if r.miss else 'Light, found' if r.hit else 'Medium, called light' if r._asdict()['false'] else 'Medium, near light'
        src = f'atlas/{i}.png'
        assert (DEST/src).is_file()
        choices.append(f'<option value="{n}">R{i+1:03d} · {name} · {r.ref:.2f} → {r.score:.3f}</option>')
        ratings = ' · '.join(str(int(v)) for v in sorted(votes[i]))
        g = sim.loc[i]
        hide = ' hidden' if n else ''
        panels.append(f"""<div class="sheet"{hide}>
        <p><b>R{i+1:03d} &nbsp; {r.seconds:.2f} s</b> &nbsp; Votes {ratings} &nbsp;·&nbsp; Average {r.ref:.2f}
        &nbsp;·&nbsp; 0.4.4 {r.baseline:.3f} &nbsp;·&nbsp; 0.4.6 {r.score:.3f} &nbsp;·&nbsp; Simulated {g.score:.3f}</p>
        <div class="twocol"><span>Original</span><span>Simulated microphone</span></div>
        <a href="{src}"><img width="1360" height="514" loading="lazy" src="{src}" alt="Four spectrograms for R{i+1:03d}"></a>
        <div class="twocol"><span>Pitch set to 160 Hz</span><span>After inverse filtering</span></div>
        <p>Original pitch {r.pitch:.0f} Hz &nbsp;·&nbsp; Adjusted H1 − H2 {r.corrected12:.2f} dB
        &nbsp;·&nbsp; Relative H1 {r.h1rel:.2f} dB &nbsp;·&nbsp; Acoustic {r.acoustic:.3f} &nbsp;·&nbsp; Harmonic {r.harmonic:.3f}</p></div>""")
    assert len(choices)==48
    return ('<label>Recording &nbsp;<select id="reader" onchange="pick(0)">'+''.join(choices)+'</select></label>'
            '<button onclick="pick(-1)">Previous</button><button onclick="pick(1)">Next</button>'+''.join(panels))


def comparisons():
    q = read('against-pitch')
    parts = []
    for j in [0,1]:
        a = q[q.path==j]
        rows = []
        for k,title in [('all','All'),('lower','Lower pitch'),('similar','Within one semitone'),('higher','Higher pitch'),
                        ('lower_larger','Lower pitch, larger size proxy'),('higher_smaller','Higher pitch, smaller size proxy'),
                        ('stable','Stable after dropping any vote'),('strict','Exclude overly light')]:
            v = a[a.subset==k].set_index('method')
            r = v.loc['score']
            rows.append([title,f'{r.left} × {r.right}',r.n]+[f'{100*v.loc[m,"rate"]:.1f}%' for m in
                                               ['baseline','score','corrected12','h1rel']])
        parts.append(table(['Light compared with near','Speakers¹','Pairs','0.4.4','0.4.6','Adjusted H1 − H2','Relative H1'],rows))
    return toggle('pairs',parts)


def sensitivity():
    d = read('interventions')
    rows = []
    for key,name in [('world','Resynthesis alone'),('gain_down','Gain −12 dB'),('pitch_down','Pitch −3 semitones'),
                     ('pitch_up','Pitch +3 semitones'),('fixed160','Set voiced pitch to 160 Hz'),
                     ('tract_down','Envelope frequencies −8%'),('tract_up','Envelope frequencies +8%'),
                     ('h1_down','Around H1 −6 dB'),('h1_up','Around H1 +6 dB')]:
        r = d[(d.model=='hard')&(d.subset=='all')&(d.condition==key)].iloc[0]
        rows.append([name,f'{r["median"]:+.3f}',f'{r.mean_abs:.3f}',r.heavier,r.lower,r.entered_light,r.left_light])
    return table(['Change','Median Δ','Mean |Δ|','Heavier','Lighter','Into light','Out of light'],rows)


def decisions():
    b,c = read('decisions'),read('corrections')
    det = read('light-detector')
    parts = []
    for j in [0,1]:
        rows = []
        def add(title,r):
            rows.append([title]+[r[k] for k in ['exact','broad','light','false_light','extreme_light','reversed','long_right']])
        for method,title in [('fixed','0.4.6 fixed'),('light_only','Fit light edge'),('light_double','Miss costs double'),
                             ('five','Fit all four edges'),('balanced','Equal weight per range')]:
            add(title,b[(b.rep==-1)&(b.model=='0.4.6')&(b.path==j)&(b.method==method)].iloc[0])
        for method,title in [('local_contrast','Adjust score with H1 − H2'),('local_both','Adjust with both cues')]:
            add(title,c[(c.rep==-1)&(c.path==j)&(c.method==method)].iloc[0])
        for threshold in [.5,1/3]:
            add(f'Light detector · {threshold:.0%}',det[(det.method=='both')&(det.path==j)&(det['mode']=='replace')&
                       (abs(det.threshold-threshold)<.001)].iloc[0])
        parts.append(table(['Rule','5 bands /130','3 bands /130','Light /18','False /112','Extreme light /5','Reversals','Long /16'],rows))
    return toggle('experiments',parts)


def run():
    html = Path(__file__).with_name('light_template46.html').read_text(encoding='utf-8')
    for name in ['readings','gallery','lines','comparisons','sensitivity','decisions']:
        html = html.replace('@'+name+'@',globals()[name]())
    (DEST/'index.html').write_text(html.replace('@css@',CSS),encoding='utf-8')


if __name__=='__main__':
    run()
