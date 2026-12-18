"""Write a local interactive 0.4.11 report with no network or playback dependencies."""
from html import escape
import json
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE.parent/'obj'
ROOT = OUT/'weight0411'
BASE = 'center-and-mic'
TRACK = {'tracker':'0.4.10 tracker','full':'Fixed pitch correction','delta':'Adaptive change',
         'delta-four':'Four cues','delta-first':'First harmonic','delta-first-limited':'First harmonic, tapered',
         'delta-uncorrected-limited':'Raw cues, tapered'}


def csv(k):
    return pd.read_csv(ROOT/(k+'.csv'))


def models():
    steady,adaptive = (ROOT/'absolute.txt').read_text(encoding='utf-8').splitlines()
    return {'adjusted':'0.4.9 adjusted',BASE:'0.4.10 protected',steady:'0.4.11 fixed response',
            adaptive:'0.4.11 adaptive','first-0.36':'0.4.11 first harmonic',
            'slope-0.36':'0.4.11 spectral slope','four-0.24':'0.4.11 four cues'}


def encode():
    pairs = csv('pairs').set_index('trial')
    votes = csv('partners').query('chosen')
    f = pd.read_csv(OUT/'weight046/light-study/readings.csv').set_index(['path','number'])
    result = []
    # The archived draw has seven right-side original answers. Balance only this new
    # review. Remap the recorded choices to the new display side without changing them.
    order = ['N7','N1','N2','N3','N4','N5','N6']+['V'+str(k) for k in range(1,9)]
    for trial,left_light in zip(order,'LRLRLRRRLRRLLRL'):
        r = pairs.loc[trial]
        a = votes[(votes['mode']==r['mode'])&(votes.light.isin([r.left,r.right]))]
        assert len(a)==1
        sides = 'LR' if r.answer==left_light else 'RL'
        row = dict(id=trial,type='Original' if r.path==0 else 'Simulated microphone',
                   raw=sides.index(r.raw),controlled=sides.index(r.controlled),gap=r.gap,
                   st=abs(r.diffST),sides=[])
        for side in sides:
            info = f.loc[(r.path,r.left if side=='L' else r.right)]
            light = side==r.answer
            label = 'lightVotes' if light else 'mediumVotes'
            individual = list(map(int,a.iloc[0][label].split('-')))
            assert np.mean(individual)==r['y'+side]
            row['sides'].append(dict(side=side,light=light,seconds=r['seconds'+side],votes=individual,
                                     p=r['p'+side],y=r['y'+side],h1=info.h1rel,tilt=info.tilt))
        result.append(row)
    with np.load(ROOT/'channel-scores.npz') as scores:
        predictions = {k:scores[k][:,:2].tolist() for k in models()}
    with np.load(OUT/'validation049/disagreements/dev.npz') as dev:
        y = dev['y'].tolist()
    return dict(pairs=result,y=y,scores=predictions)


def table(headers,rows):
    def row(tag,contents):
        return '<tr>'+''.join(f'<{tag}>{escape(str(c))}</{tag}>' for c in contents)+'</tr>'
    return '<div class="scroll"><table><thead>'+row('th',headers)+'</thead><tbody>'+''.join(
        row('td',r) for r in rows)+'</tbody></table></div>'


def stats(source,mapping,columns,labels,counts=()):
    frame = csv(source).set_index('name')
    def value(k,c):
        v = frame.loc[k,c]
        return int(v) if c in counts else f'{v:.3f}'
    return table(['Method',*labels],[[name,*[value(k,c) for c in columns]] for k,name in mapping.items()])


def panel(i):
    return f"""<div class="vote"><div class="chart raw L" id="graph{i}"><img id="image{i}" alt="Spectrogram"></div>
<div class="scale"><span>0 s</span><span>0–4 kHz ↑</span><span id="duration{i}"></span></div>
<button id="choose{i}">Choose</button><div class="stats" hidden id="description{i}"></div></div>"""


def plot(i):
    return f"""<figure><strong>{['Original','Simulated microphone'][i]}</strong>
<svg id="plot{i}" viewBox="0 0 362 360" role="img" aria-label="Model along x, listener mean up y"></svg>
<figcaption id="error{i}"></figcaption></figure>"""


def render():
    data = encode()
    options = ''.join(f'<option value="{i}">{r["id"]} · {r["type"]}</option>' for i,r in enumerate(data['pairs']))
    menu = ''.join(f'<option value="{key}" {"selected" if key==BASE else ""}>{name}</option>'
                   for key,name in models().items())
    cues = csv('channel-cues').pivot(index='path',columns='cue',values='fraction')
    channels = csv('channels').set_index(['path','name'])
    conds = dict(original='Original',mild='Mild',medium='Standard simulation',strong='Strong',
                 close='Close mic',pops='Air bursts',clipping='Clipping',headset='Headset band',
                 room='Room reflections',auto_gain='Automatic gain')
    lookup = table(['Condition','H1 order','Slope order','Light MAE, prior','Light MAE, H1','False light, prior','False light, H1'],
        [[label,f'{cues.at[k,"h1rel"]:.0%}',f'{cues.at[k,"tilt"]:.0%}',
          *[f'{channels.at[(k,m),"light"]:.3f}' for m in (BASE,'first-0.36')],
          *[int(channels.at[(k,m),"falseLight"]) for m in (BASE,'first-0.36')]]
          for k,label in conds.items()])
    stats_abs = stats('panel',models(),['mae','light','middle','heavy','long','missed','falseLight','big'],
                      ['MAE','Light','Medium','Heavy','≥10 s','Miss /32','False /218','Error >1'],['missed','falseLight','big'])
    stats_mics = stats('channel-summary',models(),['mae','light','heavy','long','mic','missed','falseLight','large'],
                       ['MAE','Light','Heavy','≥10 s','Mic gap','Miss /128','False /872','Error >1'],['missed','falseLight','large'])
    counts = ['native','sim','both','clear','tt','VVDpraat','VVDrubber','DSFDpraat','DSFDrubber']
    directions = stats('rule',TRACK,counts,['Orig /12','Sim /12','Both','Clear','Devices /32',
                         'P /12','R /12','DSFD P /3','DSFD R /3'],counts)
    response = stats('rule',TRACK,['contrast','realEqual','ttGapEqual','ears_micEqual','ears_closeEqual',
                        'ears_worldEqual','ears_praatEqual','ears_rubberEqual'],
                        ['Raw change','Real mic','Device range','Sim mic','Close','WORLD','Praat','Rubber Band'])
    external = stats('external',models(),['world','praat','rubber','real','flips','substantial','both','hard'],
                     ['WORLD','Praat','Rubber Band','Real mic','Flips','Flips >.10','Both /307','Hard /28'],
                     ['flips','substantial','both','hard'])
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Which voice sounds lighter? · TimbraTune 0.4.11</title>
<style>{(HERE/'review411.css').read_text(encoding='utf-8')}</style></head>
<body><header><div class="heading">TIMBRATUNE / 0.4.11 <span>VOCAL WEIGHT STUDY · OFFLINE</span></div>
<h1>Two voices, almost the same model score</h1>
<p class="lead">Can a spectrogram tell us which voice listeners rated lighter? I picked 4 of 7 originals and 4 of 8 simulated recordings correctly. The extra harmonic view helped a little. I couldn’t reliably tell them apart.</p>
<nav><a href="#review">Try the pairs</a><a href="#clues">Acoustic clues</a><a href="#ratings">Accuracy</a>
<a href="#conditions">Microphones</a><a href="#tracking">Tracking attempts</a><a href="#method">Method</a></nav></header>
<section id="review"><h2>Try the same comparisons</h2>
<p>Each pair contains one missed light voice and one medium voice. The model gave both a medium score, within 0.05 of one another. Start with N7, the only selected pair where both recordings last at least ten seconds.</p>
<div class="card">
<div class="tools"><label>Pair <select id="trials">{options}</select></label>
<label>View <select id="view"><option value="raw">Blind excerpt</option><option value="controlled">160 Hz + harmonic detail</option><option value="whole">Full recording</option></select></label></div>
<p class="sub" id="detail"></p>
<h3 aria-live="polite" id="verdict"></h3>
<div class="grid">{panel(0)}{panel(1)}</div>
<p id="observed"></p><p class="sub" id="caption"></p>
<div class="pager"><button id="previous">Previous</button><button id="show">Reveal without guessing</button>
<button id="next">Next pair</button><button id="reset">Reset</button></div>
<p class="sub" id="total" aria-live="polite"></p>
</div>
<p class="sub">Your choices stay in this tab and disappear on reload. The labels come from four listener votes per recording. A vote describes perception. It cannot establish a physiological diagnosis.</p>
<details><summary>How the blind test worked</summary>
<p>I picked a side before seeing the listener means. I then reviewed the same pairs with pitch held at 160 Hz and a strip of formant-corrected harmonics. That second pass produced 5/7 and 5/8. Picking the higher pitch alone produced the same totals. Selecting the slightly lower model score gave 6/7 and 5/8.</p>
<p>The original random draw placed every light voice on the right in the original condition. This weakens the test. The review above rebalances placement and remaps my saved choices. Full recordings were added after scoring. Neither is another blind trial. Speakers recur across conditions, so the two totals should stay separate.</p>
<p>Five original pairs and five simulation pairs kept the same listener ordering after dropping any one vote from each side. In each condition only one pair kept both category labels for every such omission. Relative order is easier to defend than the boundary.</p></details></section>
<section id="clues"><h2>Which acoustic clues survived?</h2>
<p>On the seven original pairs, the lighter voice had a steeper decline in upper harmonics in 7/7 cases and a stronger first harmonic relative to frame level in 6/7. These were exploratory measurements after the reveal. Several other cues were tested.</p>
<p>The same model scores allowed 35 pairings of seven missed light speakers with 25 possible medium partners. Giving each light speaker equal weight, first harmonic strength (H1) got the order right 79% of the time on originals, 56% through the standard simulation and 46% under strong degradation. All three comparisons use the same 35 pairings.</p>
<aside><b>What happens within similar vowel sounds?</b> Matching voiced frames on pitch, three resonance peaks and relative level left 24 pairings with at least five matches, covering six light speakers. All six had stronger relative H1, but the median difference was only 0.096 dB. Requiring ten matches reduced that to 4/6.</aside>
<p>These observations suggest a useful clue that changes with the microphone and the sounds sampled. They don’t support relabeling any recordings.</p></section>
<section id="ratings"><h2>Did better clues improve the absolute score?</h2>
<p>Each dot represents one of 125 speakers held out from fitting their own estimate. The 16 light voices are orange. A point to the right of the diagonal means the model scored the voice heavier than listeners did. The green band spans ±0.5 points. Hover for values.</p>
<label>Estimate <select id="model">{menu}</select></label>
<div class="grid" id="dots">{plot(0)}{plot(1)}</div>
{stats_abs}
<p>Mean absolute error (MAE) uses the 1–7 listener scale, where lower scores mean lighter. Each person appears twice. A miss means a light voice scored at least 3.4. A false light reading means a score below 3.4 on any other voice. Heavy begins at 4.6 for this summary.</p>
<p>The four-cue adjustment recovered three light readings from two people and added two false light readings relative to 0.4.10. The first-harmonic variant had the lowest light error but recovered only one of the original 15 misses. Only 14 original recordings reach ten seconds, two of them light.</p></section>
<section id="conditions"><h2>Ten recording conditions</h2>
<p>H1 and slope order use the same 35 original pairings. Error and false light counts use the whole panel for that condition. Prior means 0.4.10 protected. H1 adds a correction based on first-harmonic strength relative to similar model scores and pitches.</p>
{lookup}
<h3>Eight additional paths beyond the original and standard simulation</h3>
{stats_mics}
<p>These 1,000 measurements repeat the same 125 speakers. The mic gap is the mean absolute movement from the original recording. Some channel types were previously used for microphone correction, so this is a stress test on familiar material.</p>
<aside><b>How much was simply lowering scores?</b> The first-harmonic adjustment reduced light error from 0.4500 to 0.3795. A score-only adjustment with equal average downward movement reached 0.3985. The acoustic cue contributed about 0.019 of the 0.071 improvement. Medium error rose from 0.377 to 0.402. Overall error rose from 0.413 to 0.423.</aside>
<details><summary>External controls and real microphone rankings</summary>
{external}
<p>Pitch columns show mean absolute movement on the same 37 EARS speakers against an unshifted reconstruction. WORLD used ±5 semitones, Praat ±3 and Rubber Band ±2.5. Real mic uses 86 paired long VCTK readings. The 307 Thin judgments apply to 79 speakers on other text. They are an indirect check. Flips count opposite orders across mics. Flips above 0.10 require that margin on both paths. Both counts agreement with the proxy on both. Hard is the earlier subset of 28 pitch-opposed pairs that 0.3.2 alone ordered correctly on mic 1.</p></details></section>
<section id="tracking"><h2>Tracking a change between attempts</h2>
<p>The tracker estimates the direction of change for one person. In the first two columns, teachers tried to become heavier. Each teacher was held out from their own fit. The devices column repeats eight intended changes by one person across four microphones.</p>
<p>P and R make pitch work against weight. We raised the intended heavier attempt and lowered the lighter one with Praat (P) or Rubber Band (R). The intervention may alter perceived weight too. DSFD repeats three very short comparisons by one demonstrator.</p>
{directions}
<p>Both requires the correct direction on the original and simulated paths. Clear requires a margin above 0.10 on both. This margin is a diagnostic convention. The edited pairs and instructions do not have independent listener votes.</p>
<p>The adaptive change was trained to predict a signed correction. The four-cue and first-harmonic rules accept the correction only when its direction agrees with the acoustic evidence. The tapered variants phase it out between three and six semitones of measured pitch separation. Raw cues skip the pitch adjustment of the cues themselves.</p>
<aside><b>Why keep the existing tracker?</b> The first-harmonic rule improved the hardest teacher results to 8/12 with both edit methods. It lost five correct device comparisons. Tapering brought four back but reduced those teacher results to 4/12 and 6/12. The taper was tried after seeing these losses.</aside>
<details><summary>Did the methods shrink all changes?</summary>
{response}
<p>Raw change is the mean response to intended teacher steps. The other columns scale each method to the 0.4.10 tracker’s response, then compare unwanted changes. Smaller is better. Real mic compares the same speech on two mics. Device range measures how far a particular contrast moves across four devices. Sim mic and close use EARS. The adjustment for response size is retrospective and never used at inference.</p></details></section>
<section id="method"><h2>What this study can support</h2>
<p>The blind review is small. The four listener ratings describe a thick–thin impression used here as a weight reference. Original utterances differ in words and vowels. The pitch changes are artificial, the intended changes come from very few people, and training choices have been revisited on this panel. The paired intervals in the files describe speaker resampling conditional on those choices.</p>
<p><b>Decision</b> Keep the new corrections experimental. No listener label, app setting or calibration default changed. The most useful next data would be long same-person attempts with natural pitch and weight changes in opposite directions and independent judgments of those exact takes.</p>
<p><a href="../weight0410/index.html">Previous study</a> · <a href="pairs.csv">Blind choices and scores</a> · <a href="frames.csv">Matched frames</a> · <a href="channel-intervals.csv">Paired intervals</a> · <a href="channels.csv">All conditions</a> · <a href="rule.csv">Tracking results</a></p></section>
<script id="study" type="application/json">{json.dumps(data,allow_nan=False,separators=(',',':'))}</script>
<script>{(HERE/'review411.js').read_text(encoding='utf-8')}</script>
</body></html>"""
    (ROOT/'index.html').write_text(html,encoding='utf-8')
    print('Wrote',len(html),'characters and',len(data['pairs']),'paired reviews')


if __name__=='__main__':
    render()
