"""Generate a local, self-contained continuous comparison and a case-level audit."""
import numpy as np
import pandas as pd
from results47 import STYLE,table,esc
from combined49 import DIR,read,LEAD,ADJUSTED
from panel47 import load,KEEP

DISPLAY = {'three-way':'0.4.8 mean','duration':'Duration alone','phase-1-0':'Mean + phase',
           'phase-1-1':'Phase with consistency',LEAD:'Duration + phase',
           ADJUSTED:'Duration + pitch-adjusted phase'}


def csv(name):
    return pd.read_csv(DIR/(name+'.csv'))


def fmt(x):
    if isinstance(x,(float,np.floating)):
        return f'{x:.4f}'
    return str(x)


def grid(data,keys,headers):
    return table(headers,[[DISPLAY.get(k,k),*[fmt(v) for v in row]]
                          for k,row in data[keys.split()].iterrows()])


def cloud(d,key,ch):
    p,y = d['p'][list(d['methods']).index(key),:,ch],d['y']
    def pos(t):
        return 44+(t-1)*50
    def vert(t):
        return 328-(t-1)*50
    def line(x,y,a,b,color):
        return f'<path d="M{x} {y}L{a} {b}" stroke="{color}" fill="none"/>'
    def label(x,y,t):
        return f'<text x="{x}" y="{y}" text-anchor="middle">{t}</text>'
    parts = ['<svg viewBox="0 0 372 380" role="img" aria-label="'+esc(DISPLAY[key])+'">',
             '<rect width="100%" height="100%" fill="white" rx="9"/>',
             '<path d="M44 328V303L319 28H344V53L69 328Z" fill="#e1f3eb"/>']
    for i in range(1,8):
        parts.extend([line(pos(i),28,pos(i),328,'#d7e3e3'),line(44,vert(i),344,vert(i),'#d7e3e3'),
                      label(pos(i),345,i),label(30,vert(i)+4,i)])
    parts.extend([line(44,328,344,28,'#187567'),label(194,366,'Model score →'),
                  '<text transform="translate(14 175) rotate(-90)" text-anchor="middle">Listener mean →</text>'])
    for j in np.argsort(abs(p-y)):
        e = abs(p[j]-y[j])
        color = '#b83413' if e>1 else '#265d95'
        radius = 4.7 if d['seconds'][j]>=10 else 3.2
        info = f'R{KEEP[j]+1:03d} · {d["seconds"][j]:.1f} s · listeners {y[j]:.2f} · model {p[j]:.3f}'
        parts.append(f'<circle cx="{pos(p[j]):.2f}" cy="{vert(y[j]):.2f}" r="{radius}" '
                     f'fill="{color}" fill-opacity=".64" stroke="white" stroke-width=".55">'
                     f'<title>{esc(info)}</title></circle>')
    return '<figure><figcaption>'+esc(DISPLAY[key])+'</figcaption>'+''.join(parts)+'</svg></figure>'


def listener_section(d,stats):
    headers = ['Estimator','Error','3× cost','Light','Medium','Heavy','≥10 s','90th % error','Over 1','Mic gap']
    body = grid(stats.loc[list(DISPLAY)],'mae cost light medium heavy long p90 big gap',headers)
    body += """<p>The continuous 1–7 scale runs from light to heavy. Four judgments give one mean per speaker.
    We compare the same 125 speakers on original audio and a simulated microphone copy. Both use the original
    listener mean. The microphone gap measures stability. The 3× cost gives extra weight to errors toward
    the center and tolerates 0.125 points in either direction. Lower is better in every column.</p>
    <p>Light, medium and heavy summarize targets for 16, 72 and 37 readers, split at 3.4 and 4.6 for reporting.
    The 14 recordings of at least ten seconds include only two light voices. All model fits use continuous ratings.</p>"""
    group = stats.loc[['three-way','duration',LEAD,ADJUSTED]].copy()
    keep = (d['seconds']>=10)&(d['y']<3.4)
    group['long_light'] = [abs(d['p'][list(d['methods']).index(k),keep,:2]-d['y'][keep,None]).mean()
                           for k in group.index]
    body += '<h3>How much carries over to long light voices?</h3>'
    body += grid(group,'clean mic long long_light',['Estimator','Original','Simulated','Long, 14 readers',
                                                   'Long and light, 2 readers'])
    body += """<p>The two long light examples were already relatively accurate. Their average hardly
    changed with pitch adjustment. Most of the light-voice improvement came from shorter samples.</p>"""
    for ch,label in enumerate(['Original recordings','Simulated microphone']):
        body += f'<details {"open" if ch==0 else ""}><summary>{label}</summary><div class="clouds">'
        body += ''.join(cloud(d,k,ch) for k in ['three-way',LEAD,ADJUSTED])+'</div></details>'
    body += """<p>Green covers ±0.5 points. Orange marks absolute errors over one point. Larger dots are long recordings.
    Hover for exact scores. A point right of the diagonal means the model heard a heavier voice than listeners did.</p>"""
    rows = []
    for key in ['three-way','duration',LEAD,ADJUSTED]:
        y = d['y']
        e = d['p'][list(d['methods']).index(key),:,:2]-y[:,None]
        row = [DISPLAY[key]]
        for x in [e[y<3.4],-e[y>=4.6]]:
            row.extend([int((x>.125).sum()),int((x<-.125).sum()),int((x>.5).sum())])
        rows.append(row)
    body += '<h3>Which direction did we miss?</h3>'+table(
        ['Estimator','Light inward / 32','Outward','Inward >½','Heavy inward / 74','Outward','Inward >½'],rows)
    body += """<p>Inward and outward counts exclude the ±0.125 tolerance. Each reader contributes two paths.
    The pitch-adjusted correction reduces the inward pull on light voices. A clear inward bias remains.
    Outward misses also fell from one to zero.</p>"""
    return body


def uncertainty():
    ci = csv('intervals')
    votes = csv('listeners')
    rows = []
    for k in [LEAD,ADJUSTED]:
        for group in ['all','light','medium','heavy','long']:
            r = ci[(ci.id==k)&(ci.base=='three-way')&(ci.metric=='mae')&(ci.group==group)].iloc[0]
            rows.append([DISPLAY[k],group,int(r.n),int(r.better),int(r.worse),fmt(r.delta),
                         f'{r.low:+.4f} to {r.high:+.4f}'])
    a = table(['Against the mean','Group','Speakers','Better','Worse','Δ error','95% interval'],rows)
    a += '<p>Paired bootstrap over 20,000 draws of speakers. Both paths stay together. Negative differences favor the new estimate.</p>'
    rows = []
    for row in votes[votes.id.isin([LEAD,ADJUSTED])].itertuples():
        rows.append([DISPLAY[row.id],DISPLAY[row.base],fmt(row.median),f'{row.low:+.4f} to {row.high:+.4f}'])
    a += '<h3>What if listeners had voted differently?</h3>'+table(
        ['Estimator','Reference','Median Δ error','95% sensitivity range'],rows)
    return a+"""<p>We also sampled each speaker’s four existing votes with replacement, then sampled speakers
    10,000 times. Predictions stayed fixed. Both ranges cross zero. This cannot simulate a different
    listener population. The resampling excludes model selection and retraining uncertainty.
    We chose these variants after exploring this panel. Every score is held out by speaker, but a fresh
    independently rated panel is still needed to confirm the improvement.</p>"""


def cases(d):
    v,_ = load()
    y = d['y']
    p,q,r = d['p'][[0,-2,-1],:,:2]
    former = abs(p-y[:,None])>1
    now = abs(r-y[:,None])>1
    rows = []
    for i,j in zip(*np.where(former|now)):
        outcome = 'Still over 1' if former[i,j] and now[i,j] else 'New' if now[i,j] else 'Within 1'
        rows.append([f'R{KEEP[i]+1:03d}',('Original','Mic')[j],f"{d['seconds'][i]:.1f}",
                     ' '.join(map(str,sorted(v[KEEP[i]].astype(int)))),f'{y[i]:.2f}',
                     f'{p[i,j]:.3f}',f'{q[i,j]:.3f}',f'{r[i,j]:.3f}',outcome])
    return table(['Reader','Path','Sec','Votes','Mean','0.4.8','Phase blend','Adjusted blend','Adjusted result'],rows)+"""
    <p>The original seven errors over one point involve six readers. All three original candidates missed those
    seven in the same direction. Pitch adjustment brought three back within a point and added two others.
    Average error on those seven fell from 1.193 to 1.067. All nine cases in this table are under six seconds.</p>
    <p>R011 deserves attention. Every listener chose 5. The adjusted version still predicts about 3.95 on both
    paths. R121 has votes spanning 3 to 6. The model still reads the microphone version too heavily.
    These cases were used for diagnosis only. No vote was changed.</p>"""


def mechanisms(stats,private):
    a = """<p>The original three candidates often agree, including on the largest misses. The new
    correction uses how the timing of neighboring harmonics changes across frequency. It measures
    the relationships before and after estimating a vocal tract filter. The pitch-adjusted version first
    subtracts the trend predicted by log pitch and its square, fitted only on training readers.
    This reduces one source of pitch dependence. It cannot remove every pitch cue.</p>
    <p>Each correction is capped at 0.30 points. The existing duration rule smoothly moves from the
    corrected mean toward the even pair of a neural network and a kernel estimator. It gives that
    pair 50% influence at 10 seconds and over 99% at 20 seconds. On long audio almost all the
    improvement comes from the duration rule. Keeping the full adjusted correction on the 14 long files
    increased error from 0.3951 to 0.4047 and the microphone gap from 0.1448 to 0.1615.</p>"""
    cols = 'pitch tract ears_pitch ears_words ears_close ears_pops teacher_correct teacher_correct_mic'
    hdr = ['Estimator','±3 st','Envelope','±5 st','Text','Close','Pops','Teacher / 12','Mic / 12']
    if private:
        cols += ' tt_range tt_same'
        hdr.extend(['4-mic spread','Order / 32'])
    a += grid(stats.loc[list(DISPLAY)],cols,hdr)
    a += """<p>Pitch changes use matched vocoder output as the reference. The ±3 semitone and ±8%
    envelope changes use the rated files. The envelope edit can change the source too. The ±5 semitone,
    different text, bass boost and air bursts use 37 EARS speakers. Measurements are absolute movement,
    with no listener labels for these edits. Real changes of phrasing can change weight.</p>
    <p>The direction checks use three teachers, two phrases and two intended weight changes.
    Clips last 1.31–2.49 seconds. The adjusted version lost three microphone comparisons, ending on
    −0.016, −0.035 and −0.069 points instead of positive changes. These are tiny reversals, still
    important if the app tried to coach from very short attempts.</p>"""
    a += '<h3>Does timing add anything beyond pitch?</h3>'
    a += grid(csv('shortcuts').set_index('id'),'mae cost light medium heavy gap pitch tract',
              ['Correction','Error','Cost','Light','Medium','Heavy','Mic gap','±3 st','Envelope'])
    a += """<p>Each row includes duration weighting. The last two subtract a trend learned from pitch,
    then from pitch, three formants and duration. A separate control kept both microphone paths together
    and shuffled the correction targets among ten training readers close in pitch. None of 500 shuffles
    matched 0.3840. Median shuffled error was 0.3938. This is a diagnostic on a selected variant.
    It cannot establish that the remaining signal is purely vocal weight.</p>"""
    a += '<h3>What happened to the pulse estimates?</h3>'
    a += grid(csv('evidence').set_index('id').loc[['three-way','pulse-1-residual','phase-1-residual','all-1-residual']],
              'mae cost light heavy fixed added ears_pitch',
              ['Residual test','Error','Cost','Light','Heavy','Resolved','New','±5 st'])
    a += """<p>On 216 synthetic signals, the half-height width followed 148 of 180 increases in known pulse
    duration. A normalized amplitude quotient proxy followed 113. At a fixed duration the median range of
    measured width across pitch, vowels and tract scales was 0.236. The median effect of changing the open
    fraction all the way from 0.35 to 0.85 was 0.215. These estimates are unsuitable as direct open
    quotient readouts. Real vocal fold contact would require independent measurements.</p>"""
    return a


def direction():
    a = """<p>Here the final correction itself learns with the continuous asymmetric loss.
    The original three estimators stay fixed. All rows use the same 3× evaluation cost.
    Score uses a slope and offset. Phase uses the harmonic descriptors. Adjusted removes
    a pitch trend first. The correction has a smooth 0.30-point limit.</p>"""
    a += grid(csv('direction').set_index('id'),'mae cost light medium heavy long big light_in heavy_in',
              ['Fit','Error','Cost','Light','Medium','Heavy','≥10 s','Over 1','Light in','Heavy in'])
    return a+"""<p>Increasing the score-only penalty from 1× to 5× improves light voices at the expense of
    medium voices. With pitch adjustment the light error goes the other way, from 0.4402 to 0.4520.
    The 2× and 3× versions both have six large misses. Keep the 3× preference for comparing experiments.
    There is little evidence for applying another strong inward penalty on top of the original models.</p>"""


def time_section(private):
    def get(name):
        d = csv('time-'+name)
        return d[(d.method=='mean')&(d.model=='all')].set_index('window')
    df = get('rated')
    ears = get('ears')
    cols = 'mae clean mic gap external words'
    df['external'] = ears.gap
    df['words'] = ears.words
    hdr = ['Window','Error','Original','Simulated','Mic gap','EARS gap','New text']
    if private:
        df = df.join(get('tt')[['range','same']])
        hdr.extend(['4-mic spread','Order / 32'])
        cols += ' range same'
    a = grid(df,cols,hdr)
    comparison = csv('time-rated')
    select = (comparison.method=='mean')&comparison.window.isin(['whole','10s-half'])
    results = comparison[select].copy()
    keys = 'mae gap'
    names = ['Method and window','Long error','Mic gap']
    if private:
        results = results.merge(csv('time-tt'),on=['model','window','method'],validate='one_to_one')
        keys += ' range same'
        names.extend(['4-mic spread','Order / 32'])
    results.index = results.model+' · '+results.window
    a += '<details><summary>Each candidate with and without windows</summary>'
    a += grid(results,keys,names)
    a += """<p>Split changes the estimator emphasis between lighter and heavier scores.
    Focus uses separate light and heavy regression heads. Even gives a network and a kernel estimator
    equal weight. All averages the three finished predictions. Every candidate lost some accuracy
    on long rated files when using overlapping ten-second windows.</p></details>"""
    a += """<p>Each row uses the same long files. Half and quarter indicate the nominal stride relative to
    window length. Starts are evenly spaced to cover both ends. A window longer than the file uses
    the whole file, so only three recordings actually change at 15 seconds. The 10-second half-stride
    error change is +0.0231, with a paired 95% interval of −0.0341 to +0.0732.</p>
    <p>The table uses simple averages for the three-way mean. We also tested medians, equal time coverage
    and weighting by reliable frames. Whole-file scoring had the lowest error in this comparison.
    The WAV extraction uses a consistent resampling path. It changes the whole-file control by less than
    0.003 points per candidate compared with the earlier cached embeddings.</p>"""
    if private:
        a += """<p>Eight simultaneous four-device takes contribute the same central 30 seconds in each layout.
        The 32 order checks reuse six attempts by one person across four devices. They compare two intended
        heavier attempts with four lighter ones. No independent listener judgment exists for these takes.</p>"""
    return a


def calibration(private):
    ext = csv('bias-external')
    table1 = ext[ext['mode']=='stored'].set_index('id')
    table1['wrong'] = ext[ext['mode']=='wrong-channel'].set_index('id').gap
    table1['other'] = ext[ext['mode']=='other-person'].set_index('id').gap
    a = """<p>The reference is three seconds of natural speech from a different reading by the same person.
    The test uses 37 speakers with six simulated channel changes and a native path. We compare
    each processed copy to its processed native counterpart. Native drift measures how much the
    calibration changes the original reading. A mismatched reference can reveal apparent gains that
    do not depend on knowing the device.</p>"""
    a += grid(table1,'gap wrong other drift vs_raw close headset',
              ['Three-second profile','Matched','Wrong path','Other reader','Native drift','Vs raw','Close','Headset'])
    a += """<p>Stability gives extra influence to estimators predicted to move less when the device changes.
    It lowers the matched gap by 0.0037, but using the wrong channel gives almost the same result.
    The difference of −0.0003 has a 95% interval from −0.0012 to +0.0006. Other-reader controls match
    the channel class. Individual simulated responses can differ. The broad correction helps close speech
    and hurts headset speech.</p>"""
    if private:
        personal = csv('bias-personal')
        a += '<h3>One reference across different attempts</h3>'
        a += grid(personal[personal['mode']=='stored'].set_index('id'),'span worst correct contrast',
                  ['Four real inputs','Mean spread','Worst spread','Order / 128','Mean contrast'])
        a += """<p>One three-second clip from each of six full attempts serves in turn as the profile.
        We exclude that attempt from both sides of each comparison. The same 32 comparisons repeat
        with four possible other profiles. The 128 decisions are dependent.
        A single offset preserves ordering but does little for the spread. Correcting many input
        features cuts the mean spread by 21% and loses eight comparisons overall.</p>
        <p>On full files, a constant device pattern accounts for 58.5% of the squared deviations from
        each attempt’s four-device average. A diagnostic using all four devices from just one prior attempt
        increases the spread from 0.614 to 0.657. Averaging the other five attempts reduces it to 0.481.
        That requires simultaneous devices and does not establish accuracy on a phone.</p>"""
    a += '<details><summary>All feature corrections and the rated self-calibration check</summary>'
    t = csv('calibration')
    g = csv('self').set_index('id')
    g['transfer'] = t[t['mode']=='stored'].set_index('id').gap
    a += grid(g,'mae cost gap room_mae angle_mae transfer',['Feature correction','Error','Cost','Gap',
                                                      'Rooms','Angles','EARS gap'])
    return a+"""<p>Each rated speaker has a single reading. Here the file provides its own reference.
    Only the EARS column uses an independent reading. No rated test of transfer to another attempt
    is possible with these files.</p></details>"""


def run(private):
    stats = csv('combined').set_index('id')
    d = read(DIR/'combined.npz')
    out = """<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>TimbraTune 0.4.9 · Vocal weight</title><style>"""+STYLE+"""
    .clouds{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,285px),1fr));gap:15px}
    figure{margin:.65rem 0}figcaption{text-align:center;font-weight:600;margin:.55em}
    .clouds svg{width:100%;font-size:12px;fill:#1d333e}
    details{margin:.7rem 0}summary{cursor:pointer;color:#125a55;font-weight:650;padding:.5rem 0}
    .note{border-left:4px solid #22806a;background:#e6f4ef;padding:1rem 1.25rem}
    th,td{font-variant-numeric:tabular-nums}a{overflow-wrap:anywhere}
    </style><main><header><div class="eyebrow">TIMBRATUNE &nbsp; / &nbsp; OFFLINE STUDY &nbsp; / &nbsp; 0.4.9</div>
    <h1>Can harmonic timing help us hear light voices?</h1>
    <p class="note"><strong>Light-voice error fell from 0.501 to 0.440.</strong>
    The pitch-adjusted blend also improved heavy voices, while the other phase blend had the lowest
    average error. Both were slightly less stable across simulated microphones on the rated files.
    Keep full-file scoring and retain the option to skip calibration.</p><nav>"""
    choices = [('ratings','Listener agreement',listener_section(d,stats)),
               ('uncertainty','Uncertainty',uncertainty()),('cases','Large misses',cases(d)),
               ('signal','Acoustic evidence',mechanisms(stats,private)),
               ('penalty','Penalty strength',direction()),('time','Time windows',time_section(private)),
               ('profile','Calibration',calibration(private))]
    out += ''.join(f'<a href="#{key}">{label}</a>' for key,label,_ in choices)+'</nav></header>'
    for key,label,text in choices:
        out += f'<section id="{key}"><h2>{label}</h2>{text}</section>'
    out += """<section><h2>Study notes</h2><p>Ten repetitions of five speaker-disjoint folds on LibriTTS-VI.
    Five exclusions carry over unchanged. Models trained on 100 readers predict each remaining group of 25.
    Correction targets come from inner held-out estimates. The earlier checkpoints reproduce 195,000
    saved scores within 0.000002 points on this machine. The separate transfers use models fitted to all 125.
    No private examples or external listening controls were used for fitting.</p>
    <p>The phase and pulse measurements draw on
    <a href="https://www.dafx.de/paper-archive/2018/papers/DAFx2018_paper_64.pdf">harmonic phase analysis</a>,
    <a href="https://www.isca-archive.org/interspeech_2017/mokhtari17_interspeech.html">inverse filtering</a>
    and <a href="https://www.csc.kth.se/utbildning/kth/kurser/DT2212/Singing%20Alku%20et%20al%20JASA.pdf">normalized amplitude quotient</a>.
    The <a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC7485927/">limits of inverse filtering</a>
    matter when pitch or vowels change. The implementations here are experimental.</p>
    <h3>Download local tables</h3><nav>"""
    files = ['combined','intervals','listeners','evidence','phase','shortcuts','direction','strength','cases',
             'time-rated','time-ears','calibration','bias-external','bias-teacher','synthetic']
    if private:
        files.extend(['time-tt','bias-personal','devices'])
    out += ''.join(f'<a href="{key}.csv">{key}</a>' for key in files)
    (DIR/'index.html').write_text(out+'</nav></section></main></html>',encoding='utf-8')


if __name__=='__main__':
    import sys
    run('--private' in sys.argv)
