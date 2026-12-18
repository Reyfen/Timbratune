"""Frozen five-way diagnostic. Run before the acoustic study or any cut-point fitting."""
import numpy as np
import pandas as pd
from grid import ROOT, OUT, population

DEST = ROOT/'light-study'
LEVELS = ['Overly heavy','Heavy','Medium','Light','Overly light']
CUT = np.array([2.8,3.4,4.6,5.2])
LEGACY = np.array([8.75,10,12.5,13.75])
PATHS = ['Original','Simulated microphone']


def load():
    d = pd.read_csv(OUT/'vi.tsv',sep='\t')
    votes = 8-d['thick-thin'].str.split('-',expand=True).to_numpy(float)
    ref = population('weight')
    assert votes.shape==(130,4) and ref.speaker.nunique()==130
    np.testing.assert_allclose(votes.mean(1),ref.weight)
    with np.load(ROOT/'channel-scores.npz') as v, np.load(ROOT/'weight-nested.npz') as w, np.load(ROOT/'measured-scores.npz') as r:
        scores = {'0.3.2':v['032'][:,:2],'0.4.4':w['044'],'0.4.6':r['hard'][:,:2]}
    return votes,scores


def categories(v,model=None):
    old = model=='0.3.2'
    z = 4-np.digitize(v,LEGACY if old else CUT)
    if old:
        z[(v<0)|(v>=20)|~np.isfinite(v)] = -1
    else:
        assert np.isfinite(v).all()
    return z


def matrices():
    votes,scores = load()
    truth = categories(votes.mean(1))
    assert np.bincount(truth).tolist()==[17,21,74,13,5]
    summary,rows = [],[]
    groups = np.array([0,0,1,2,2])
    expected = {'0.3.2':[50,50],'0.4.4':[99,101],'0.4.6':[97,101]}
    for j,path in enumerate(PATHS):
        for model,v in scores.items():
            est = categories(v[:,j],model)
            ok = est>=0
            broad = np.sum(ok&(groups[truth]==groups[est]))
            assert broad==expected[model][j]
            summary.append(dict(model=model,path=path,n=len(v),valid=int(ok.sum()),
                                right=int((truth==est).sum()),broad=int(broad)))
            for i,tag in enumerate(LEVELS):
                use = truth==i
                valid = ok&use
                c = np.bincount(est[valid],minlength=5)
                n = use.sum()
                assert c.sum()==valid.sum()>0
                for k,output in enumerate(LEVELS):
                    rows.append(dict(model=model,path=path,reference=tag,estimated=output,
                                n=n,valid=valid.sum(),invalid=n-valid.sum(),count=c[k],
                                percent=100*c[k]/valid.sum(),percent_all=100*c[k]/n))
    return pd.DataFrame(summary),pd.DataFrame(rows)


CSS = """*{box-sizing:border-box}body{margin:0;background:#f3f5f5;color:#172d3a;font:16px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}header{background:#152e3d;color:#fff}
header>div,main{max-width:1120px;padding:24px clamp(14px,4vw,48px);margin:auto}h1,h2,h3{line-height:1.16;letter-spacing:-.03em}h1{font-size:clamp(28px,4vw,44px);margin:.35em 0}h2{font-size:28px}h3{margin:0;font-size:23px}
p{max-width:86ch;margin:10px 0}header p{color:#d2e8e7}header a{color:#abeee6;margin-right:24px}
a{color:#00675e}article{background:white;border:1px solid #d5dfdf;border-radius:12px;padding:18px;margin:12px 0 20px;break-inside:avoid}
.scroll{overflow:auto}table{width:100%;border-spacing:3px;white-space:nowrap}td,th{padding:7px 10px;text-align:center;font-size:14px}tbody th,thead th:first-child{text-align:left;position:sticky;left:0;background:white}td{border-radius:4px;min-width:94px}td b{font-size:17px}td small,th small{display:block;font-weight:450}th small,.note{color:#486175}.note,small{font-size:13px}.line{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}.label{letter-spacing:.11em;font-size:12px;font-weight:700;color:#9be0d5}.teal{color:#08665d}.rust{color:#9e421d}.note{margin:7px 0 0}.notice{border-left:4px solid #cc813e;background:#fff2df;padding:12px 16px}
@media print{body{background:white}header{background:white}header *,header p{color:#152e3d}nav{display:none}article{page-break-inside:avoid}td,th{padding:3px 4px;min-width:0}td b{font-size:13px}*{print-color-adjust:exact}}"""


def cell(r):
    match = r.reference==r.estimated
    rgb = '0,113,102' if match else '194,83,27'
    bg = f'rgba({rgb},{.06+.9*r.percent/100:.3f})' if r.count else '#f0f3f4'
    color = '#fff' if r.percent>=68 else ('#6a7c87' if not r.count else '#122530')
    return (f'<td style="background:{bg};color:{color}"><b>{r.percent:.1f}%</b>'
            f'<small>{r.count} / {r.valid}</small></td>')


def run():
    DEST.mkdir(parents=True,exist_ok=True)
    stats,df = matrices()
    df.to_csv(DEST/'six-matrices.csv',index=False,float_format='%.7f')
    stats.to_csv(DEST/'summary.csv',index=False)
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Where weight readings land · Six matrices</title><style>{CSS}</style>
<header><div><div class="label">TIMBRATUNE &nbsp; / &nbsp; 01 &nbsp; FIXED BOUNDARIES</div><h1>Where weight readings land</h1>
<p>130 different readers, each rated by four listeners. Read across a row to see where the algorithm placed that group. Each recording appears once per table.</p>
<nav><a href="#original">Original</a><a href="#simulated">Simulated microphone</a><a href="#rules">Boundaries</a><a href="six-matrices.csv">Download counts</a></nav></div></header>
<main><p><strong class="teal">Teal marks the correct range.</strong> <strong class="rust">Orange marks a different range.</strong> Darker cells contain a larger share of the row. The count beneath each percentage shows the denominator.</p>
<p class="notice">The categories are provisional. Listeners rated thickness on seven steps. We grouped their averages into five ranges. Only five recordings fall in the lightest group, so one voice changes that row by 20 percentage points.</p>"""
    for j,path in enumerate(PATHS):
        desc = ('The original audio retains its recording environment.' if j==0 else
                'The same utterances pass through a virtual microphone with coloration, proximity changes, one reflection and noise at 20 dB SNR. Listener labels stay fixed.')
        html += f'<section id="{path.split()[0].lower()}"><h2>{path}</h2><p>{desc}</p>'
        for s in stats[stats.path==path].itertuples():
            part = df[(df.path==path)&(df.model==s.model)]
            html += (f'<article><div class="line"><h3>{s.model}</h3><span><b>{s.right} / 130</b> exact · '
                     f'{100*s.right/130:.1f}% &nbsp; | &nbsp; {s.broad} / 130 in three broad ranges</span></div>'
                     '<div class="scroll"><table><thead><tr><th>Listeners ↓ &nbsp; Model →</th>'+
                     ''.join(f'<th scope="col">{k}</th>' for k in LEVELS)+'</tr></thead><tbody>')
            for tag in LEVELS:
                row = part[part.reference==tag]
                r = row.iloc[0]
                note = f'{r.n} voices' + (f' · {r.invalid} invalid' if r.invalid else '')
                html += (f'<tr><th scope="row">{tag}<small>{note}</small></th>'+
                         ''.join(cell(t) for t in row.itertuples())+'</tr>')
            html += '</tbody></table></div>'
            if s.valid<s.n:
                html += (f'<p class="note">{s.n-s.valid} outputs outside the release scale count as misses in the headline. '
                         'Row percentages use valid outputs only. The CSV also gives percentages of all recordings in each row.</p>')
            html += '</article>'
        html += '</section>'
    html += """<section id="rules"><h2>How the categories were assigned</h2>
<p>Higher means heavier on the reversed 1–7 scale. The provisional lower bounds are 2.8 for light, 3.4 for medium, 4.6 for heavy and 5.2 for overly heavy. Values under 2.8 are overly light. Equality goes to the heavier range.</p>
<p>0.3.2 uses a different scale. Its three original ranges meet at 10 and 12.5. We extended this spacing linearly to 8.75 and 13.75 solely for this comparison. Scores outside [0, 20) remain invalid. Version 0.4.4 uses the archived benchmark, and 0.4.6 uses the four-expert model. Both use predictions for speakers held out of training.</p>
<p>Rows are normalized independently and rounded to one decimal place. The three-range comparison merges each outer range with its neighbor. A score of light for an overly light voice is therefore a five-range error and a three-range hit.</p>
<p><a href="index.html">Explore the light voice study and boundary experiments</a></p></section></main></html>"""
    (DEST/'six-matrices.html').write_text(html,encoding='utf-8')
    print(stats.to_string(index=False))
    for (path,model),block in df.groupby(['path','model'],sort=False):
        print(path,model,block['count'].values.reshape(5,5).tolist(),'invalid',block.invalid.values[::5])


if __name__=='__main__':
    run()
