"""Render the independent evidence separately from the original point-error panel."""
from html import escape
import numpy as np
import pandas as pd
from external049 import MODELS,examples,votes
from freeze import DEST,KEYS,verify

LABEL = dict(zip(MODELS,['0.4.8 mean','Duration only','0.4.9 phase','0.4.9 adjusted','Pitch only']))
COLORS = ['#486879','#a99170','#3466bf','#04756f','#979aa5']


def csv(name):
    return pd.read_csv(DEST/(name+'.csv'))


def table(head,rows):
    data = ''.join('<tr>'+''.join('<td>'+escape(str(s))+'</td>' for s in row)+'</tr>' for row in rows)
    return ('<div class="scroll"><table><thead><tr>'+''.join('<th>'+escape(h)+'</th>' for h in head)
            +'</tr></thead><tbody>'+data+'</tbody></table></div>')


def pct(v):
    return f'{v:.1%}'


def comparisons(rows):
    results = []
    for label,z in rows:
        scores = z.set_index('model')
        assert len(scores)==len(MODELS)
        results.append([label,int(z.pairs.iloc[0]),*[pct(scores.loc[k,'value']) for k in MODELS]])
    return table(['Listener comparison','Pairs',*LABEL.values()],results)


def uncertainty(groups):
    data = []
    for key,z in groups:
        for v in z[z.model.isin(['phase','adjusted'])].itertuples():
            def interval(low,high):
                return f'{100*low:+.1f} to {100*high:+.1f}'
            data.append([key,LABEL[v.model],f'{100*v.vs_mean:+.1f}',interval(v.lo_mean,v.hi_mean),
                         f'{100*v.vs_duration:+.1f}',interval(v.lo_duration,v.hi_duration)])
    return table(['Test','Candidate','Δ vs mean','95% interval','Δ vs duration','95% interval'],data)


def plot(x,k,color):
    points = []
    for n,r in enumerate(x.itertuples()):
        u = 45+(getattr(r,k)-1)*52
        v = 310-(6-r.bright)*56
        title = f'Listener brightness {r.bright:.2f} · weight {getattr(r,k):.2f} · {r.pitch:.0f} Hz · {r.seconds:.1f} s'
        points.append(f'<circle cx="{u:.2f}" cy="{v:.2f}" r="2.6" fill="{color}" fill-opacity=".41"><title>{title}</title></circle>')
    lines = []
    for j in range(7):
        a = 45+j*52
        lines.append(f'<path d="M{a} 30V310"/><text x="{a}" y="328">{j+1}</text>')
    for j in range(6):
        b = 310-j*56
        lines.append(f'<path d="M45 {b}H357"/><text x="32" y="{b+4}">{j+1}</text>')
    return f"""<figure><figcaption>{LABEL[k]}</figcaption>
    <svg viewBox="0 0 385 364" role="img" aria-label="Model weight and reverse brightness for {len(x)} readers">
    <rect x="45" y="226" width="312" height="84" fill="#ecf2e5"/>
    {''.join(lines)}{''.join(points)}
    <text x="200" y="350">Model weight · light to heavy</text>
    <text transform="translate(14 172) rotate(-90)">Listener score · bright to dark</text></svg></figure>"""


def charts():
    x = examples('libri',verify())['long'].join(votes())
    return '<div class="plots">'+''.join(plot(x,k,COLORS[MODELS.index(k)]) for k in ['mean','phase','adjusted'])+'</div>'


def relative_section():
    data = csv('vctk-order')
    def subset(attr='Thin',group='all',sample='long'):
        return data[(data.attr==attr)&(data.subset==group)&(data['sample']==sample)]
    body = """<p>VCTK-RVA listeners indicated which speaker in a pair sounded thinner.
    We checked whether that speaker received the lower weight score on a long reading.
    This tests the order of two speakers. It cannot give an absolute error in points.</p>"""
    body += comparisons([('All eligible Thin judgments',subset()),('Similar pitch (≤2 semitones)',subset(group='near')),
        ('Thinner voice lower by >2 semitones',subset(group='opposed')),
        ('Same normalized text only',subset(sample='identical')),('Second microphone',subset(sample='long-mic2')),
        ('All durations of sentence 023',subset(sample='all023')),('Different sentence 021',subset(sample='second'))])
    body += """<p>Both candidates recovered 7 comparisons that the mean missed and lost 10 it got right.
    There were 68 reversals by more than half a point for phase, 69 for adjusted and 62 for the mean.
    When the thinner voice had a clearly lower pitch, both candidates recovered only 14 of 102.
    When it had a clearly higher pitch, both recovered 27 of 41.
    The pitch-only reference always chooses the higher voice as lighter.</p>
    <p>These 307 pairs involve 79 people among 88 eligible long readers. We kept both endpoints
    together in each comparison. Removing any one speaker still leaves both candidates behind the mean.
    The small difference remains uncertain when groups of speakers are resampled.</p>
    <h3>Other attributes give a different answer</h3>"""
    body += comparisons([(k,subset(attr=k)) for k in ['Thin','Rich','Slim','Coarse']])
    body += """<p>The public VCTK-RVA data distinguish <b>Thin</b> (单薄) from <b>Slim</b> (细).
    Our primary check uses Thin. In the 206 pairs with both Thin and Bright labels, the speaker
    marked thinner was always the one marked less bright. Of the 42 pairs with Thin and Slim judgments,
    those attributes pointed to the same speaker only 22 times. All 69 shared Thin and Rich judgments
    pointed to opposite speakers. Scoring well on Slim gives little evidence of solving Thin.</p>
    <p>The other panel combines brightness and thinness. Its raw averages agree with the VCTK-RVA Thin
    direction on 165 comparisons, disagree on 126, and tie on 16. The same people contributed different
    speech to the original surveys and to our replay. No ratings were inverted to improve the result.</p>"""
    return body


def dream_section():
    facts = pd.concat([csv(k+'-rank') for k in ['vctk','libri']])
    stats = pd.concat([csv(k+'-brightness') for k in ['vctk','libri']])
    def select(data,corpus):
        return data[(data.corpus==corpus)&(data['sample']=='long')]
    def sub(corpus,view):
        data = select(stats,corpus)
        return data[data.subset==view]
    rows = []
    for name in ['vctk','libri']:
        z = select(facts,name).set_index('model')
        rows.append([name.upper(),z.n.iloc[0],z.bright.iloc[0],*[f'{z.loc[k,"rho"]:.3f}' for k in MODELS]])
        rows.append(['After pitch adjustment','—','—',*[f'{z.loc[k,"adjusted"]:.3f}' for k in MODELS[:4]],'—'])
    body = """<p>Eight experts used a six-position scale from dark/rich to bright/thin. This question bundles
    two perceptions. The model was never fitted to these readers or votes. We compare rank order with the
    reverse of the average brightness score, so higher agreement means heavier predictions for darker voices.
    The second row for each corpus removes a quadratic trend in log pitch from both ranks.</p>"""
    body += table(['Spearman correlation','Readers','Bright ≥4.5',*LABEL.values()],rows)
    body += charts()
    body += """<p>Each dot represents one of 740 fresh audiobook readers. The vertical axis uses 7 minus
    mean brightness, from 1 bright to 6 dark. The shaded region contains the 100 brighter voices.
    The axes have different meanings. There is no ideal diagonal on this plot.</p>
    <h3>Did the models order well-separated judgments correctly?</h3>
    <p>Require at least one full rating step between the two speaker averages. Similar pitch means no more
    than two semitones apart. Bright pairs require the brighter reader to average at least 4.5 of 6.</p>"""
    checks = csv('brightness-checks')
    def extra(k):
        return checks[(checks.corpus=='libri')&(checks.subset==k)]
    body += comparisons([('VCTK · similar pitch',sub('vctk','near')),
                         ('Audiobooks · all',sub('libri','separated')),
                         ('Audiobooks · similar pitch',sub('libri','near')),
                         ('Audiobooks · bright and similar pitch',sub('libri','near-bright')),
                         ('Audiobooks · within ½ semitone',extra('tight')),
                         ('Audiobooks · no speaker reused',extra('disjoint')),
                         ('Audiobooks · brighter but lower by >2 semitones',extra('opposed'))])
    body += """<p><b>The duration rule accounts for almost all the gain at similar pitches.</b>
    Across 25,124 comparisons, phase got one fewer right than duration alone and adjusted got 13 more.
    In the 7,250 bright, similar-pitch comparisons, duration alone beat both new blends.
    When the brighter reader had a lower pitch by more than two semitones, phase improved
    from 29.4% for the mean to 33.4%, still only about one in three.</p>
    <p>The final three checks are exploratory. The disjoint check greedily pairs the nearest
    pitches within two semitones, using each reader at most once. The opposing-pitch subset is defined
    against the pitch baseline, which necessarily scores zero on it.</p>
    <p>We checked how informative these labels are on 40 earlier, eligible LibriTTS-VI readers who also
    appear in DreamVoiceDB. The correlation between listener thickness and reverse brightness was 0.479.
    After accounting for pitch it was 0.272. Those readers are excluded from all fresh comparisons.</p>
    <h3>Paired changes in percentage points</h3>"""
    v = csv('vctk-order')
    v = v[(v['sample']=='long')&(v.attr=='Thin')]
    body += uncertainty([('Thin',v[v.subset=='all']),('Thin · similar pitch',v[v.subset=='near']),
                         ('Books · similar pitch',sub('libri','near')),
                         ('Books · bright, similar pitch',sub('libri','near-bright'))])
    return body+"""<p>Positive favors the new blend. We resampled speakers 5,000 times and multiplied
    the two endpoints’ sample counts to weight each pair. The same draw applies to all models.
    Pairs share speakers. These intervals describe speaker sampling, excluding judge and task variation.</p>"""


def controls():
    legacy = csv('legacy-order')
    a = """<h3>Which judgments survived a real microphone change?</h3>
    <p>These are the same 307 Thin pairs on both microphones. A flip means the algorithm changed
    which voice it called lighter. It can repeat an incorrect answer.</p>"""
    m = csv('paired-microphones')
    a += table(['Estimator','Mic 1 correct','Mic 2 correct','Flips','Both correct','Both wrong'],
               [[LABEL.get(r.model,'0.3.2'),r.first,r.second,r.flipped,r.both_correct,r.both_wrong]
                for r in m.itertuples()])
    a += """<p>On mic 1, the release got 94 right that the adjusted blend missed, while the adjusted blend
    got 57 right that the release missed. The release advantage disappeared on mic 2. A change of input
    reversed 92 release judgments, compared with 34 for each new blend. The new blends still got 163
    comparisons wrong on both microphones.</p>
    <details><summary>More 0.3.2 comparisons on fresh audio</summary>
    <p>We used the original 0.3.2 raw order. No conversion to listener points is needed.
    The last column counts an invalid endpoint as a missed comparison.
    The second column of rates counts only comparisons with two in-range scores.</p>"""
    a += table(['Corpus','Judgment','Pairs','In range','Raw order','In-range only','Invalid = miss'],
               [[r.corpus,r.comparison,r.n,r.valid,pct(r.all_raw),pct(r.valid_only),pct(r.including_invalid)]
                for r in legacy.itertuples()])
    a += """</details><h3>How much did the correction change?</h3>
    <p>The duration rule gives the even pair of a neural model and a kernel estimator more influence on long
    readings. Each phase correction is limited to 0.30 points before the duration blend attenuates it.
    This makes duration alone an essential control.</p>"""
    data = pd.concat([csv(k+'-movement') for k in ['vctk','libri']])
    a += table(['Corpus','Variant','Recordings','Median length','Mean change','95th %','Change >0.05'],
               [[r.corpus,LABEL[r.model],r.n,f'{r.seconds:.2f} s',f'{r.difference:.3f}',f'{r.p95:.3f}',r.over05]
                for r in data[data['sample']=='long'].itertuples()])
    t = csv('vctk-transfer')
    rows = []
    for key,label in [('long-mic2','Two real microphones'),('second','Sentence 021'),('short','Sentence 003')]:
        z = t[t.comparison==key].set_index('model')
        rows.append([label,z.n.iloc[0],*[f'{z.loc[k,"mean"]:.3f}' for k in KEYS]])
    a += """<h3>Movement on the same speakers</h3><p>Mean absolute change in score, in points, from
    the long VCTK reading. Both microphones must exceed ten seconds for the matched comparison.
    A change between sentences can include real variation in vocal delivery.</p>"""
    return a+table(['Comparison','Speakers',*[LABEL[k] for k in KEYS]],rows)


def page():
    head = """<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>TimbraTune · Fresh voices</title><style>
    *{box-sizing:border-box}body{margin:0;background:#f5f6f3;color:#19354a;font:16px/1.53 system-ui,sans-serif}
    main{max-width:1180px;width:96%;margin:auto;padding:28px 1.4vw 5rem}header{padding-bottom:26px}
    .tag{font-weight:bold;font-size:13px;color:#09675e;letter-spacing:.12em}
    h1{font-size:clamp(34px,4.4vw,61px);letter-spacing:-.04em;line-height:1.04;margin:20px 0}
    h2{font-size:clamp(23px,3vw,32px);line-height:1.16;letter-spacing:-.02em}h3{margin-top:30px}
    header p{font-size:19px}p{max-width:89ch}a{color:#08665d;text-underline-offset:3px}
    nav{display:flex;flex-wrap:wrap;gap:10px 24px}section{border-top:1px solid #cad7d9;padding:12px 0 25px}
    .scroll{overflow:auto;background:white;border-radius:10px}
    table{width:100%;border-spacing:0;font:14px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums}
    th,td{padding:10px 12px;text-align:right;white-space:nowrap}th{text-align:right;background:#e5efee}
    th:first-child,td:first-child{text-align:left;font-weight:600}td{border-top:1px solid #e6edef}
    tr:hover td{background:#edf4fd}.plots{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,295px),1fr));gap:12px}
    figure{background:white;border-radius:10px;margin:12px 0;padding-top:12px}figcaption{text-align:center;font-weight:600}
    svg{width:100%;font-size:12px;fill:#274155}text{text-anchor:middle}path{stroke:#dbe4e6;fill:none}
    .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;margin:24px 0}
    .cards div{background:#13394d;color:white;border-radius:12px;padding:22px}
    .cards div:nth-child(2){background:#285b8f}.cards div:nth-child(3){background:#086a62}
    strong{display:block;font-size:32px;line-height:1.35}small{display:block;color:#e3edf2;font-size:14px}
    </style><main><header><div class="tag">TIMBRATUNE &nbsp; / &nbsp; EXTERNAL CHECK &nbsp; / &nbsp; 0.4.9</div>
    <h1>How well did the blends travel?</h1>
    <p>Neither new blend beat the earlier mean on the primary thinness comparison.
    The public labels describe speakers and mix several aspects of timbre. We still need
    direct judgments on the exact long recordings to confirm a gain in perceived weight.</p>
    <div class="cards"><div><small>0.4.8 mean</small><strong>138 / 307</strong>45.0% ordered correctly</div>
    <div><small>0.4.9 phase</small><strong>135 / 307</strong>44.0% ordered correctly</div>
    <div><small>0.4.9 pitch-adjusted</small><strong>135 / 307</strong>44.0% ordered correctly</div></div>
    <nav><a href="#thin">Thinness</a><a href="#bright">Brightness</a><a href="#controls">Controls</a>
    <a href="#method">Evidence</a><a href="legacy032.html">0.3.2 scatterplots</a>
    <a href="listen.html">Blind listening</a></nav></header>"""
    long = csv('libri-movement').query('sample=="long"').iloc[0]
    extra = f"""<section id="method"><h2>Which evidence counts?</h2>
    <p>We froze the mean, duration rule and both full-data phase blends from 87b8dde before the first
    comparison. No fitting, voice calibration or model-based sample selection took place. All primary audio
    is uninterrupted and longer than ten seconds. These are new speakers for the supervised weight
    comparison. We cannot exclude exposure in an upstream pretrained embedding model.</p>
    <p>We used all published <a href="https://github.com/VtaD2025-Challenge/vTAD">VCTK-RVA comparisons</a>,
    following the authors’ <a href="https://arxiv.org/html/2505.09661v1">descriptor definitions</a>.
    The right endpoint is stronger in the named attribute. We removed a conflicting pair in both orders
    and four pre-existing app fixture speakers. There were 506 eligible Thin pairs before limiting duration
    and matching the sentence. We scored 1,217 files from 106 remaining <a href="https://doi.org/10.7488/ds/2645">VCTK 0.92</a>
    readers. Sentence 023 on mic 1 yielded 88 long voices. For the matched-text check, two different
    transcripts and one missing transcript left 85 verified readings.
    The resulting 288 comparisons on identical text confirm the primary pattern.</p>
    <p>The <a href="https://huggingface.co/datasets/Higobeatz/DreamVoiceDB">DreamVoiceDB raw table</a>
    has 110 VCTK IDs and 790 numeric reader IDs, differing from the 100 and 800 on its
    <a href="https://dreamvoiceconversion.github.io/dataset.html">description page</a>. We relied on the IDs
    and eight raw votes per row. After excluding all 41 overlaps with the original 130 readers,
    749 remained. Nine lacked an eligible long file. We chose the utterance closest to 12 seconds among
    those estimated above 10.01 seconds using <a href="https://huggingface.co/datasets/ylacombe/libritts_r_tags">metadata</a>.
    The 740 verified <a href="https://www.openslr.org/141/">LibriTTS-R</a> recordings range from
    {long.minimum:.2f} to {long.maximum:.2f} seconds. The median is {long.seconds:.2f} seconds.
    Public speaker IDs do not identify the exact recording heard by each rater.</p>
    <p>The earlier <a href="https://github.com/sony/LibriTTS-VI">LibriTTS-VI</a> manual labels already
    informed development. Estimated labels for additional speech are excluded.
    No alternative public panel with compatible explicit weight judgments on these exact long files
    was verified.</p>
    <h3>A direct recording-level check</h3>
    <p>The <a href="listen.html">offline listening test</a> uses 48 recordings drawn without looking at model
    estimates. Half come from the bright end of the proxy scale. Four clips repeat to measure listener
    consistency. No audio plays automatically. Responses stay local. No new human judgments have yet
    been collected. This is a deliberately enriched test and cannot estimate prevalence.</p></section>"""
    html = head+'<section id="thin"><h2>Who sounded thinner?</h2>'+relative_section()+'</section>'
    html += '<section id="bright"><h2>What did the brightness panel hear?</h2>'+dream_section()+'</section>'
    html += '<section id="controls"><h2>Other comparisons</h2>'+controls()+'</section>'+extra
    names = ['vctk-order','thin-pitch','shared-labels','vctk-brightness','libri-brightness',
             'vctk-rank','libri-rank','brightness-checks','legacy-order','paired-microphones','bridge','vctk-transfer']
    html += '<section><h2>Local tables</h2><nav>'+''.join(
        f'<a href="{name}.csv">{name}</a>' for name in names)+'</nav></section></main></html>'
    (DEST/'index.html').write_text(html,encoding='utf-8')


if __name__=='__main__':
    page()
