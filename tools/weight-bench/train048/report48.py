"""Self-contained local report. No audio, names, or outside connections."""
from argparse import ArgumentParser
import numpy as np
import pandas as pd
from results47 import STYLE,table,esc
from inner48 import DIR
from assess48 import read
from gates48 import MAIN

KEYS = ['split','focus','even','all','neural-quality','hard-neural-quality','linear-quality',
        'stable-linear-quality','duration','time-linear','residual-quality']
NAMES = ['Split','Focused heads','Even pair','Three-way mean','Neural blend','Neural pick',
         'Linear blend','Stable linear','Duration rule','Duration + linear','Neural correction']
labels = dict(zip(KEYS,NAMES))


def csv(name):
    return pd.read_csv(DIR/(name+'.csv'))


def view(df,titles,keys=KEYS):
    values = []
    for key in keys:
        line = [labels.get(key,key)]
        for col in titles:
            val = df.loc[key,col]
            if col in ['big','correct','correct_mic','preferred','same','best_matches','best_clear']:
                line.append(int(val))
            elif col in ['change','shift']:
                line.append(f'{val:.1%}')
            else:
                line.append(f'{val:.4f}' if col in ['cost','repeat_cost'] else f'{val:.3f}')
        values.append(line)
    return table(['Method',*titles.values()],values)


def cloud(stack,path):
    z = stack['outer'][:,:,path,:].mean(0,dtype=float)
    body = ['<svg viewBox="0 0 510 505" role="img" aria-label="Listener means and ranges across three estimators">']
    X = lambda x:54+70*(x-1)
    Y = lambda y:446-70*(y-1)
    for i in range(1,8):
        body.append(f'<path d="M54 {Y(i)}h420M{X(i)} 26v420" stroke="#e0e9e9"/>'
                    f'<text x="{X(i)}" y="467" text-anchor="middle">{i}</text>'
                    f'<text x="40" y="{Y(i)+5}" text-anchor="end">{i}</text>')
    body.append('<path d="M54 446L474 26" stroke="#e2ece4" stroke-width="12.37"/>'
                '<path d="M54 446L474 26" stroke="#69897f" stroke-dasharray="4 4"/>'
                '<text x="264" y="493" text-anchor="middle">Model estimate · light to heavy</text>'
                '<text transform="translate(16 236) rotate(-90)" text-anchor="middle">Listener mean · light to heavy</text>')
    for i in np.argsort(abs(z.mean(1)-stack['y'])):
        y = stack['y'][i]
        x = z[i].mean()
        color = '#b33f23' if abs(x-y)>1 else '#006e74'
        tip = (f'R{stack["keep"][i]+1:03d} · listeners {y:.2f} · mean {x:.2f} · split {z[i,0]:.2f}'
               f' · focused {z[i,1]:.2f} · even {z[i,2]:.2f}')
        body.append(f'<g><title>{tip}</title><path d="M{X(z[i].min()):.2f} {Y(y)}H{X(z[i].max()):.2f}"'
                    f' stroke="{color}" stroke-width="1.7" opacity=".70"/><circle cx="{X(x):.2f}" cy="{Y(y)}"'
                    f' r="4" fill="{color}" stroke="white" stroke-width=".55" opacity=".77"/></g>')
    return ''.join(body)+'</svg>'


def private_panel():
    tabledata = csv('matched-checks')
    methods = ['split','focus','even','all',MAIN,'linear-quality','duration','time-linear']
    rows = []
    for k in methods:
        v = tabledata[tabledata.id==k].set_index('mode')
        rows.append([labels[k],*[f"{v.loc[m,'range']:.3f}" for m in ['full','joined','spaced','continuous','thirds']],
                     f"{v.loc['continuous','same']} → {v.loc['thirds','same']}"])
    return """<section><h2>Matched recordings on four real microphones</h2>
    <p>These eight simultaneous takes include six attempts from the same person. We aligned microphones by energy onsets.
    Each number is the mean distance between the highest and lowest readings across four mics. Lower is steadier.
    The full takes last roughly 39 to 58 seconds. Each comparison after that holds the audio samples fixed.</p>"""+table(
    ['Method','Full take','Joined 30 s','Same 3 × 10 s','Continuous 30 s','Same 3 × 10 s','Order / 32'],rows)+"""
    <p><b>The original three-way mean moved from 0.622 to 0.415 points</b> when splitting the same uninterrupted
    30 seconds into thirds and averaging the results. Six of eight takes improved. The last column checks the order
    of two intended heavier attempts against four intended lighter attempts on each microphone before and after splitting.
    This fell from 30 to 29 out of 32. The 32 comparisons reuse six attempts, and they have no independent listener ratings.</p>
    <p>The joined control compares one concatenation of early, middle and late excerpts with the mean of their three separate
    scores. Seven of eight takes had a smaller range for the three-way mean. The joined and continuous controls partly
    overlap. Neither demonstrates absolute accuracy.</p>
    <details><summary>Where the full takes disagree</summary>
    <p>For the two high-pitch, large-size attempts, the three-way mean placed the intended heavy take below the light
    take by 0.15 and 0.24 points on two devices. It placed it above by 0.83 and 0.26 on the other two. All three
    individual candidates gave the same ordering on each device. Forcing each of the four channel models in turn also
    preserved that split for the three-way mean. With just the central 30 seconds the sign agreed across all four,
    although one gap was only 0.017 points. The choice of excerpt matters here. These are attempted qualities,
    so we cannot tell which microphone was closer to perception.</p></details></section>"""


def render(private):
    df = csv('metrics').set_index('id')
    stack = read('stack')
    ci = csv('intervals')
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>TimbraTune · Choosing an estimator</title><style>{STYLE}</style><body><main>
    <header><div class="eyebrow">TIMBRATUNE &nbsp; / &nbsp; WEIGHT RESEARCH &nbsp; / &nbsp; 0.4.8</div>
    <h1>How much can we learn by choosing among three estimators?</h1>
    <p class="big">Giving the three equal influence was competitive with all 43 strategies on held-out speakers.
    The primary neural blend reduced preference cost from 0.2857 to 0.2848. Its advantage is small enough to be sampling noise.</p>
    <p>The 125 listener-rated speakers have one recording each. Both the original and a simulated microphone
    count equally. Separate speech samples test repetition, changes of voice and microphone sensitivity.</p></header>
    <section><h2>Do the estimators disagree in the right places?</h2>
    <div class="graph grid"><div><h3>Original</h3>{cloud(stack,0)}</div>
    <div><h3>Simulated microphone</h3>{cloud(stack,1)}</div></div>
    <p>Each dot is the three-way mean for one take. The horizontal segment spans the three candidate scores.
    The diagonal shows exact agreement with listeners. Hover for individual estimates.
    <b style="color:#b33f23">Orange marks a miss over one point.</b> All three candidates missed on the same side by
    over one point for each of the seven orange dots. These are six speakers. No weighted average of these three
    displayed estimates could fix those cases.</p>
    <p>Among 113 speakers with a unique lowest-cost candidate, Split won 31, Focused heads 42 and Even pair 40.
    Just 35 speakers had a lead above 0.05 cost units. The neural gate favored the winner in 17 of those 35 cases.
    If we already knew the listener ratings, picking the best single method per speaker would score 0.2310.
    This is a hypothetical benchmark.</p>"""
    page += table(['Distance between candidates','Readings','Mean error','Errors over 1'],
                  [[r.group,r.n,f'{r.mae:.3f}',r.big] for r in csv('agreement').itertuples()]) + """
    <p>Three large errors occurred when all predictions were within 0.1 points. Agreement alone is unsafe as a confidence score.</p></section>
    <section><h2>Performance on the same speaker folds</h2>
    <p>Cost is the agreed 3× directional penalty. Other errors use absolute points on the 1–7 scale.
    Lower is better. The light, medium and heavy groups contain 16, 72 and 37 speakers. Only 14 recordings
    last at least ten seconds. Just two of those are light.</p>"""
    page += view(df,dict(cost='Cost',mae='All',light_mae='Light',mid_mae='Medium',heavy_mae='Heavy',long_mae='≥10 s',big='Over 1 / 250'))
    page += """<p>Split favors a network on the light side and a kernel on the heavy side. Focused heads give
    extra training emphasis to their respective sides. Even pair divides influence equally between a kernel and
    a network. The three-way mean averages those three finished estimates. Every original candidate uses 5× training.</p>
    <p>The neural and linear blends infer weights from the three estimates, their differences, duration and signal
    quality. Neural pick selects the largest weight. Stable linear penalizes weight changes more strongly across
    microphones. The duration rule smoothly moves from the three-way mean toward Even pair for longer takes.
    Duration + linear averages those two rules. Neural correction can move the mean by up to 0.25 points.</p>"""

    pairs = [('all','previous'),('all','split'),(MAIN,'all'),('linear-quality','all'),('stable-linear-quality','all'),
             ('time-linear','all'),('duration','all')]
    rows = []
    for key,base in pairs:
        u = ci[(ci.id==key)&(ci.base==base)&(ci.metric=='cost')&(ci.group=='all')].iloc[0]
        rows.append([labels[key],labels.get(base,'0.4.6 refit'),f'{u.delta:+.4f}',f'{u.low:+.4f} to {u.high:+.4f}',
                     int(u.better),int(u.worse)])
    page += '<h3>How reliable are the differences?</h3>'+table(
        ['Method','Compared with','Cost difference','95% interval','Better','Worse'],rows)+"""
    <p>Negative favors the first method. Counts omit tied speakers. We drew 20,000 paired bootstrap samples of the 125
    speakers, keeping both channels together. The intervals omit uncertainty from comparing many methods and collecting new data.
    None of the adaptive methods clearly beats the three-way mean. The neural blend was the primary test.
    Stronger consistency penalties and the duration-plus-linear blend were follow-up experiments.</p></section>
    <section><h2>Does a speaker need a permanent choice?</h2>
    <p>On each held-out speaker we compared the original recording with its simulated copy. Switch measures how often the
    most heavily weighted candidate changed. Reassigned measures the average fraction of weight moved between candidates.
    Both use individual folds before averaging. Mic gap compares the final continuous scores after averaging.</p>"""+view(
        df,dict(change='Switch',shift='Reassigned',mic_gap='Mic gap',room_cost='Room cost',angle_cost='Angle cost',
                clean_steps='Teacher / 12',mic_steps='Mic / 12'),
        ['all',MAIN,'linear-quality','stable-linear-quality','hard-neural-quality','time-linear'])+"""
    <p>We also used one phrase from a teacher to set the weights for a different phrase. Keeping the neural blend
    fixed and recomputing it on each attempt both followed 10 of 12 intended weight increases on original audio and 11 of
    12 simulated changes. The mean of the three methods achieved the same counts. There are only three teachers.
    These intended changes lack independent listener labels.</p>"""
    if private:
        page += """<p>On the six multi-microphone practice attempts, the neural blend followed 29 of 32 comparisons
        whether it chose weights from the current recording or averaged the other five attempts on that device.
        The four-microphone range across all eight takes moved from 0.547 to 0.546 points. The two other
        speakers had only one take, so their weights stayed unchanged. Freezing the first ten seconds of the same take
        also gave no consistent advantage in the later sections.</p>"""
    page += '</section>'
    if private:
        page += private_panel()
    comp = csv('long-checks').set_index(['id','mode'])
    ears = csv('ears-checks').set_index(['id','mode'])
    rows = []
    for k in ['split','focus','even','all',MAIN,'linear-quality','stable-linear-quality','duration','time-linear']:
        rows.append([labels[k],*[f'{comp.loc[(k,mode),field]:.3f}' for field in ['mic','words'] for mode in ['full','bookends']],
                     *[f"{ears.loc[(k,'fresh'),field]:.3f}" for field in ['close','pitch']]])
    page += """<section><h2>Independent long readings from 37 EARS speakers</h2>
    <p>Each speaker provided two regular readings of at least ten seconds. Mic compares a reading with a simulated
    microphone copy. Words compares two different readings. We tested the full files and the mean of their first and last
    ten seconds. Those sections often overlap. Close is a bass boost simulating proximity. Pitch measures the average change for
    ±5 semitone edits relative to an unshifted resynthesis.</p>"""+table(
        ['Method','Mic full','Mic sections','Words full','Words sections','Close','Pitch'],rows)+"""
    <p>The three-way mean changed less across microphones when using sections. It changed a little more across words.
    Real delivery can differ across readings. We cannot interpret all movement as measurement error.</p></section>
    <section><h2>How selection was tested</h2>
    <p>The five previously flagged speakers stayed out of every fit. We used ten repetitions of five folds, with 25
    speakers held out in each test. The selector trained on 100 speakers with estimates from models fitted on 75.
    Pair selection for those 75 used a further training split of 50. The 5,000 training appearances are repeated uses
    of the same eligible speakers. At prediction time the gate sees only the current file. No name or demographic attribute is used.</p>
    <p>Scores average the ten held-out predictions per speaker, then average the loss on the two channels. The WAV
    command instead uses a single set of full-data checkpoints. Its behavior may differ. The external examples used
    those final weights. The five exclusions did not serve as a random test set.</p>
    <nav>"""
    links = [('metrics.csv','All 43 strategies'),('intervals.csv','Paired intervals'),('shared-misses.csv','Common errors'),
             ('agreement.csv','Agreement check'),('external-checks.csv','Teacher changes'),
             ('long-checks.csv','Long readings'),('ears-checks.csv','Audio edits'),
             ('../weight047/panel/index.html','Earlier comparison')]
    if private:
        links.extend([('matched-checks.csv','Matched sections'),('local-checks.csv','Device checks'),
                      ('windows-checks.csv','First-section transfer'),('arms.csv','Channel models')])
    page += ''.join(f'<a href="{href}">{esc(text)}</a>' for href,text in links)
    page += '</nav></section></main></body></html>'
    (DIR/'index.html').write_text(page,encoding='utf-8')
    print(DIR/'index.html')


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('--private',action='store_true')
    render(parser.parse_args().private)
