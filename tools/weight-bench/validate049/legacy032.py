"""Plot archived 0.3.2 output on the exact 0.4.9 panel. No adjustment learned from listener votes."""
from pathlib import Path
import numpy as np
import pandas as pd
from panel47 import load,KEEP
from report49 import cloud,DISPLAY,STYLE
from combined49 import DIR,read,LEAD,ADJUSTED
from freeze import DEST

NAME = 'legacy032'
CH = ['Original recordings','Simulated microphone']


def graph(d,v,raw,mode,j):
    DISPLAY[NAME] = '0.3.2'
    obj = dict(methods=[NAME],p=v[None],seconds=d['seconds'],y=d['y'])
    html = cloud(obj,NAME,j)
    for i,sp in enumerate(KEEP):
        key = f'R{sp+1:03d} ·'
        html = html.replace(key,f'{key} 0.3.2 raw {raw[i,j]:.3f} ·')
    circles = ''
    for i in np.flatnonzero((raw[:,j]<0)|(raw[:,j]>=20)):
        x = 44+50*(v[i,j]-1)
        y = 328-50*(d['y'][i]-1)
        circles += f'<circle cx="{x}" cy="{y}" r="6" fill="none" stroke="#572a78" stroke-width="1.7"/>'
    return html.replace('</svg>',circles+'</svg>').replace('<figcaption>0.3.2</figcaption>',
        f'<figcaption>0.3.2 · {CH[j]}</figcaption>')


def svg(figures):
    import re
    out = '<svg xmlns="http://www.w3.org/2000/svg" width="744" height="424" viewBox="0 0 744 424">'
    out += '<rect width="744" height="424" fill="#ffffff"/>'
    for j,f in enumerate(figures):
        body = f[f.index('>',f.index('<svg'))+1:f.index('</svg>')]
        body = re.sub('<title>.*?</title>','',body)
        body = body.replace('width="100%" height="100%"','width="372" height="380"')
        out += f'<g transform="translate({372*j} 0)" font-family="Helvetica" fill="#1d333e" font-size="12">'
        out += f'<text x="192" y="24" font-size="15" font-weight="bold" text-anchor="middle">{CH[j]}</text>'
        out += '<g transform="translate(0 26)">'+body+'</g></g>'
    out += '<text x="372" y="421" text-anchor="middle" fill="#344b55" font-size="11" font-family="Helvetica">'
    out += '0.3.2   /   125 readers per plot   /   Orange = error over 1   /   Purple ring = outside the original scale</text></svg>'
    return out


def run():
    import pymupdf as fitz
    v,s = load()
    raw = s['0.3.2'][KEEP]
    d = read(DIR/'combined.npz')
    np.testing.assert_array_equal(KEEP,d['keep'])
    np.testing.assert_allclose(d['y'],v[KEEP].mean(1))
    assert raw.shape==(125,2) and np.isfinite(raw).all()
    options = {
        'Release thresholds':np.interp(raw,[0,10,12.5,20],[1,3.4,4.6,7]),
        'Straight line through the two thresholds':np.clip(4+.48*(raw-11.25),1,7),
        'Earlier five reporting ranges':np.interp(raw,[0,8.75,10,12.5,13.75,20],[1,2.8,3.4,4.6,5.2,7]),
        'Full scale, evenly spaced':np.clip(1+.3*raw,1,7)}
    html = """<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>0.3.2 · Weight comparison</title><style>"""+STYLE+"""
    .pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,395px),1fr));gap:16px}
    figure{margin:.5rem 0}figcaption{text-align:center;font-weight:650;margin:.5rem}
    svg{width:100%;font-size:12px;fill:#1d333e}details{margin:1rem 0}summary{cursor:pointer;font-weight:600}
    </style><main><div class="eyebrow">TIMBRATUNE &nbsp; / &nbsp; RELEASE REPLAY</div><h1>0.3.2 on the same 125 voices</h1>
    <p>Each dot represents one recording. The same listener judgments, durations, exclusions and two audio paths
    are used as in the <a href="../weight049/index.html">0.4.9 report</a>. Larger dots mark at least ten seconds.
    Green covers ±0.5 points and orange marks misses over one point. Purple rings mark raw readings outside
    the release scale. Hover for raw values.</p>"""
    records = []
    for k,(mode,p) in enumerate(options.items()):
        if k:
            html += '<details><summary>'+mode+'</summary>'
        figures = [graph(d,p,raw,mode,j) for j in range(2)]
        if k==0:
            img = svg(figures)
            (DEST/'legacy032.svg').write_text(img,encoding='utf-8')
            with fitz.open(stream=img.encode(),filetype='svg') as doc:
                doc[0].get_pixmap(matrix=fitz.Matrix(2,2),alpha=False).save(str(DEST/'legacy032.png'))
            html += """<p>The original 0–20 scores use different units. For display only, straight segments connect
            0 → 1, 10 → 3.4, 12.5 → 4.6 and 20 → 7. That preserves the release boundaries and endpoints.
            The three out-of-range readings are shown at the edge. No fit to the listener data was used.</p>"""
        html += '<div class="pair">'+''.join(figures)+'</div>'
        errors = abs(p-d['y'][:,None])
        html += '<p>'+' · '.join(f'{CH[j]} over one point <b>{sum(errors[:,j]>1)}/125</b>' for j in range(2))+'</p>'
        if k:
            html += '</details>'
        else:
            for j in range(2):
                for i,sp in enumerate(KEEP):
                    records.append(dict(reader=f'R{sp+1:03d}',path=CH[j],seconds=d['seconds'][i],
                                        listener=d['y'][i],raw=raw[i,j],display=p[i,j],absolute=errors[i,j],
                                        out_of_range=not 0<=raw[i,j]<20))
            print('Over one point', (errors>1).sum(0),'Raw out of range',((raw<0)|(raw>=20)).sum(0))
            html += """<p><a href="legacy032.csv">Raw and plotted values</a> · <a href="legacy032.png">Both charts</a></p>
            <h2>How much does the conversion matter?</h2>
            <p>These are display assumptions. A different conversion changes the horizontal placement and the
            orange count. The release did not predict a listener rating on a seven-point scale.</p>"""
    html += '<h2>Same readers with the newer estimators</h2>'
    for key in ['three-way',LEAD,ADJUSTED]:
        html += '<div class="pair">'+''.join(cloud(d,key,j).replace('</figcaption>',' · '+CH[j]+'</figcaption>')
                                               for j in range(2))+'</div>'
    (DEST/'legacy032.html').write_text(html+'</main></html>',encoding='utf-8')
    pd.DataFrame(records).to_csv(DEST/'legacy032.csv',index=False)


if __name__=='__main__':
    run()
