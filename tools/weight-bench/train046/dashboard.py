"""Generate a standalone local report from aggregate outputs only, without dependencies at viewing time."""
from html import escape
from numbers import Integral
from pathlib import Path
import pandas as pd
from grid import ROOT,TARGETS

READ = lambda name: pd.read_csv(ROOT/(name+'.csv'))
MIC = ['Original','Simulated']
KEYS = {'weight':'Thickness','size':'Size proxy','impression':'Gender impression',
        'breath':'Breathiness','contact':'Contact proxy'}


def fmt(x):
    if pd.isna(x):
        return '—'
    if isinstance(x,Integral):
        return f'{x:,}'
    if isinstance(x,float):
        return f'{x:.3f}'
    return escape(str(x))


def table(title,head,rows):
    cols = ''.join(f'<th scope="col">{escape(h)}</th>' for h in head)
    body = []
    for row in rows:
        assert len(row)==len(head)
        body.append(f'<tr><th scope="row">{fmt(row[0])}</th>'+
                    ''.join(f'<td>{fmt(x)}</td>' for x in row[1:])+'</tr>')
    return (f'<div class="scroll"><table><caption>{escape(title)}</caption><thead><tr>{cols}</tr></thead>'+
            '<tbody>'+''.join(body)+'</tbody></table></div>')


def panel(body):
    return '<div class="panel">'+body+'</div>'


def bar(name,n,total,style=''):
    assert 0<=n<=total
    return (f'<div class="split"><span>{escape(name)}</span><b>{int(n)} / {total}</b></div>'
            f'<div class="bar"><i class="{style}" style="width:{n*100/total:.3f}%"></i></div>')


def choose(group,views):
    buttons,output = [],[]
    for i,(label,body) in enumerate(views,1):
        checked = ' checked' if i==1 else ''
        buttons.append(f'<input type="radio" name="{group}" id="{group}{i}"{checked}>'
                       f'<label for="{group}{i}">{escape(label)}</label>')
        output.append(f'<div class="view v{i}">{body}</div>')
    return '<div class="switch">'+''.join(buttons+output)+'</div>'


def section(key,title,lead,body):
    return f'<section id="{key}"><h2>{title}</h2><p>{lead}</p>{body}</section>'


def distributions():
    df = READ('channels')
    a = READ('weight-nested').set_index('method').loc['044']
    charts = []
    for method in ['0.3.2 release','0.4.4 blend']:
        for j,k in enumerate(['o','s']):
            name = MIC[j]
            if method.startswith('0.3'):
                row = df[(df.model=='032')&(df.condition==['original','medium'][j])].iloc[0]
                hit,reverse,invalid = row.correct,row.reversed,row.invalid
            else:
                hit,reverse,invalid = a[k+'_correct'],a[k+'_opposite'],0
            items = [('Correct range',hit,''),('One range away',130-hit-invalid-reverse,'b'),
                     ('Light ↔ heavy',reverse,'bad'),('Invalid',invalid,'bad')]
            charts.append(panel(f'<h3>{method} · {name}</h3>'+''.join(bar(h,n,130,c) for h,n,c in items)))
    rows = []
    for tag,frame,method in [('0.4.4 benchmark','weight-nested','044'),('0.4.6 residual','weight-nested','residual'),
                             ('0.4.6 pooled','weight-nested','top25'),('0.4.6 pair loss','weight-objectives','pairs'),
                             ('0.4.6 conflict','opposed','flattened_either_4.0'),
                             ('0.4.6 router','router','probability_gate')]:
        z = READ(frame).set_index('method').loc[method]
        pair = lambda k:' / '.join(fmt(z[p+'_'+k]) for p in ['o','s'])
        counts = ['correct','light','false_light','long','rare','opposite']
        vals = [' / '.join(str(int(z[p+'_'+k])) for p in ['o','s']) for k in counts]
        rows.append([tag,*vals,pair('mae')])
    body = '<div class="two">'+''.join(charts)+'</div>'
    body += table('Original / simulated microphone',
                  ['Speech estimate','Right /130','Light /18','False light /112','Long /16','Conflict /11','Reversals','MAE'],rows)
    body += '<p class="note">Only two long readings were rated light. On the 11 unusual size and weight combinations, the earlier blend got one right on each path. A middle reading can hide a light voice.</p>'
    experiment = READ('binary')
    records = []
    for key,label in [('prior','Earlier refit'),('boundary_2','Move the boundary'),
                      ('detector_1','Light classifier'),('detector_2','Double the cost of a miss'),
                      ('detector_3','Triple the cost of a miss')]:
        r = experiment[experiment.method==key].sort_values('mic')
        records.append([label,*[' / '.join(map(str,r[c])) for c in ['correct','light','false_light','long','opposite']]])
    body += '<details><summary>Would a dedicated light detector help?</summary>'
    body += table('Other speakers determined which classifier and cutoff to try. All results are original / simulated.',
        ['Policy','Right /130','Light /18','False light /112','Long /16','Reversals'],records)
    body += '<p>Finding one or two additional light voices cost several false light readings. Among the 25 selected networks with different train and test processing, only 4 / 6 light examples received even one correct vote.</p></details>'
    return section('speech','Does the range match the listeners?',
        '130 readings from different speakers. Each has four thickness ratings. The middle range contains 74 readings. '
        'Error is measured in points on the seven-step scale. Long means at least ten seconds.',body)


def channels():
    base = READ('channels')
    routed = READ('measured')
    df = pd.concat([base,routed[(routed.model=='hard') & routed.condition.isin(base.condition)]])
    methods = [('032','0.3.2'),('040','0.4.0'),('prior','0.4.4 refit'),('aug','Extra channels'),('hard','0.4.6')]
    cols = [('correct','Correct',130),('flips','Range changed',130),('light','Light found',18),('long','Long correct',16)]
    views = []
    for key,label,n in cols:
        values = df.pivot(index='condition',columns='model',values=key).loc[df.condition.unique()]
        rows = [[c.replace('_',' ').capitalize(),*(r[k] for k,h in methods)] for c,r in values.iterrows()]
        desc = 'Lower is better' if key=='flips' else 'Higher is better'
        views.append((label,table(f'{label} of {n} · {desc}', ['Path',*[h for k,h in methods]],rows)))
    brief = '<details><summary>Would calibration help?</summary>'
    m = READ('calibration').query("method=='044_cpu'")
    brief += table('Separate virtual calibration study on the 0.4.4 refit',
                   ['Method','Correct /130','Long /16','Light /18','False light','MAE'],
                   [[r.setting.replace('_',' '),r.correct,r.long,r.light,r.false_light,r.mae] for r in m.itertuples()])
    brief += '<p>The known speaker response was the most useful. With unknown hardware the correction sometimes made accuracy worse. Keep a skip option.</p></details>'
    return section('mics','What changes with the microphone?',
        'All paths reuse the same listener votes. Flips count changes from each method’s own original prediction. '
        'The augmented fit adds proximity, air bursts and clipping. The headset, room and automatic gain tests use other signal changes.',
        choose('paths',views)+brief)


def rooms():
    df = READ('unseen-rooms')
    test = df[df.condition.isin(df.condition.unique()[15:])]
    labels = [('032','Release 0.3.2'),('040','Earlier 0.4.0'),('prior','0.4.4 refit'),('hard','0.4.6 four experts')]
    def summary(data,methods):
        rows = []
        for key,label in methods:
            sub = data[data.model==key]
            counts = [sub[c].sum() for c in ['correct','light','false_light','reversed','invalid','long']]
            rows.append([label,*counts,sub.mae.mean()])
        n = len(data.condition.unique())
        return table('Each path uses all 130 readings. Invalid outputs count as misses.',
                     ['Method',f'Right /{n*130}',f'Light /{n*18}','False light','Light ↔ heavy','Invalid',
                      f'Long /{n*16}','MAE'],rows)
    stats = READ('unseen-interval').iloc[0]
    cards = panel(f'<h3>Correct range in ten new rooms</h3>'+''.join(
        bar(label,test[test.model==k].correct.sum(),1300,'b' if k!='hard' else '') for k,label in labels))
    cards += panel(f'<h3>Gain over the 0.4.4 refit</h3><div class="num">+{100*stats.gain:.1f} percentage points</div>'
                   f'<p>The new method corrected {int(stats.improved)} readings and lost {int(stats.worse)}. '
                   f'The 95% interval runs from +{100*stats.lo:.1f} to +{100*stats.hi:.1f} points when resampling both speakers and rooms.</p>'
                   '<p>Most light voices still land in the middle.</p>')
    body = '<div class="two">'+cards+'</div>'+summary(test,labels)
    body += '<details><summary>Inspect the ten environments and the first 260 trials</summary>'
    pivot = test.pivot(index='condition',columns='model',values='correct')
    body += table('Correct ranges per environment',['Environment',*[label for k,label in labels],'Gain vs refit'],
                  [[name.replace('_',' ').capitalize(),*[r[k] for k,label in labels],r.hard-r.prior]
                   for name,r in pivot.iterrows()])
    body += '<h3>Two other responses per reader</h3>'
    body += summary(df[df.condition.isin(['response_a','response_b'])],labels)+'</details>'
    diag = READ('branches')
    body += '<details><summary>Which component caused the biggest errors?</summary>'
    body += summary(diag[diag.condition.isin(test.condition)],[
        ('prior_harmonics','Earlier harmonics alone'),('prior_acoustic','Earlier acoustic model'),
        ('hard','Four experts'),('guarded','Omit harmonics on difficult paths')])
    body += '<p>The last adjustment was tested after seeing the results. It finds more light voices but produces more false alarms. The four-expert method was fixed before these ten environments were tested.</p></details>'
    mics = READ('angle-rooms')
    sample = mics[mics.condition.str.startswith('mic')]
    body += '<details><summary>Check microphone angle and distance</summary>'
    body += summary(sample,labels+[('guarded','Omit harmonics on difficult paths')])
    body += '<p>Two microphone and pickup-pattern combinations per reader. Three distances from 0.5 to 5 metres and three angles from 0° to 90°. The simulated recordings match overall speech energy. This test isolates frequency response and does not model a phone held at the lips.</p></details>'
    correction = READ('restore-summary')
    rows = []
    for path,title in [('reserved','Ten rooms'),('angles','Angles'),('original','Original'),('medium','Simulated')]:
        for name,label in [('prior','Earlier refit'),('hard','Four experts'),('dry_0.1_source','Harmonic correction')]:
            r = correction[(correction.path==path)&(correction.model==name)].iloc[0]
            rows.append([title,label,r.correct,r.light,r.false_light,r.long,r.mae])
    body += '<details><summary>Can we correct the signal before judging weight?</summary>'
    body += table('An exploratory correction learned from pairs of original and altered recordings.',
        ['Test','Method','Correct','Light','False light','Long right','MAE'],rows)
    body += '<p>Reducing microphone effects on the harmonics helps in rooms, but doubles false light readings in the angle test. The tests informed this experiment, so it needs confirmation on new data.</p></details>'
    return section('rooms','Does a room change the advice?',
        'Each recording was filtered with ten measured responses held out of training. These 1,300 trials share 130 readers and the original listener labels. The detector chooses among general, narrow-band and two room models using the audio alone.',body)


def direction():
    data = READ('relative-intervals')
    rows = []
    for method,label in [('release','0.3.2'),('assisted','0.4.3 assisted'),('transfer','0.4.6 pair blend')]:
        for j,mic in enumerate(MIC):
            z = data[(data.method==method)&(data.mic==j)].set_index('measure')
            rows.append([label,mic,int(z.loc['all','correct']),76-int(z.loc['large','correct']),
                         int(z.loc['opposed','correct'])])
    body = table('Same singer, two different songs', ['Estimate','Mic','Right /324','Large wrong /76','Against pitch /34'],rows)
    teachers = READ('direction-teachers')
    songs = READ('direction-songs')
    rows = []
    for k,label in [('previous','0.4.3 threshold'),('always','0.4.6 all changes'),('previous_both','Two more checks')]:
        for j,mic in enumerate(MIC):
            h = teachers[(teachers.method==k)&(teachers.mic==j)].set_index('change')
            s = songs[(songs.method==k)&(songs.mic==j)].iloc[0]
            rows.append([label,mic,f"{h.loc['weight','heavier']} / {h.loc['weight','issued']}",
                         h.loc['resonance','issued']+h.loc['pitch','issued'],s.issued,s.wrong,s.large_wrong])
    body += table('How often would the app give advice?',
                  ['Rule','Mic','Weight right / issued¹','Other prompts /24¹','Songs issued /324','Wrong','Large wrong'],rows)
    body += '<p class="small">¹ Three voice teachers, 12 intended weight increases and 24 intended changes in pitch or resonance. Clips last 1.31–2.49 seconds. The intended changes can differ from the actual sound. No teacher examples trained the models.</p>'
    return section('change','Does a change point the right way?',
        'The singing test uses 22 people and six titles. Pairs share singers. A large change spans at least one rating point. The song and teacher tests are separate from absolute speech accuracy.',body)


def confidence():
    a = READ('confidence-groups')
    options = []
    for name,key in [('Model comparison','gate'),('Direct classifier','direct'),
                     ('Normal error model','gaussian'),('Model agreement','agreement')]:
        cards = []
        for j,mic in enumerate(MIC):
            group = a[(a.source==key)&(a.mic==j)]
            cards.append(panel(f'<h3>{mic} · {name}</h3>'+''.join(
                bar(title,row.correct,26,'b' if j else '') for title,row in
                zip(['Highest fifth','Upper fifth','Middle fifth','Lower fifth','Lowest fifth'],group.itertuples()))))
        options.append((name,'<div class="two">'+''.join(cards)+'</div>'))
    rows = []
    for j,mic in enumerate(MIC):
        for r in a[(a.source=='gate')&(a.mic==j)].itertuples():
            rows.append([f'{mic} · {r.rank}',r.correct,f'{100*r.rate:.0f}%',f'{100*r.lo:.0f}–{100*r.hi:.0f}%',
                         r.mae,r.p90,r.big])
    more = '<details><summary>Model comparison groups and 95% Wilson intervals</summary>'
    more += table('Group 1 ranks highest. P90 is the 90th percentile of absolute error.',
                  ['Group','Right /26','Observed','Interval','MAE','P90','Miss >1'],rows)+'</details>'
    return section('ranking','How does the earlier ranking compare?',
        'Each bar shows correct 0.4.4 ranges in a group of 26. The scores only rank the readings. '
        'Small groups and inconsistent ordering make a precise confidence percentage premature.',
        choose('confidenceView',options)+more)


def calibration():
    df = READ('certainty-groups')
    metrics = READ('certainty-metrics')
    views = []
    for path,title in [('original','Original'),('medium','Simulated'),('reserved','Ten rooms'),('narrow','Narrow band')]:
        sel = (df.method=='separate') & (df.condition==path)
        rows = []
        for r in df[sel].itertuples():
            rows.append([r.band,r.n,r.people,f'{100*r.mean:.1f}%',r.correct,f'{100*r.hit:.1f}%',
                         f'{100*r.lo:.0f}–{100*r.hi:.0f}%',r.mae,r.p90,r.big])
        body = table('Groups with at least one observation. P90 is the error that 90% of these readings stayed within.',
            ['Predicted %','Readings','People','Mean forecast','Right','Observed','95% interval','MAE','P90','Miss >1'],rows)
        body += '<p class="small">Intervals resample speakers and, in the ten-room test, shared rooms. These descriptive intervals can be too narrow in tiny groups or when all examples agree.</p>'
        subset = metrics[metrics.condition==path].set_index('method')
        body += (f'<p class="small">Average squared probability error (Brier score) was {subset.loc["separate","brier"]:.3f}. '
                 f'A constant forecast based on training accuracy scored {subset.loc["constant","brier"]:.3f}. Lower is better.</p>')
        views.append((title,body))
    df = READ('consensus')
    votes = df[(df.model=='hard')&(df.scene=='original')].set_index('subset')
    rows = []
    for k,label in [('stable','Stable vote'),('fragile','Sensitive to one vote'),
                    ('light_stable','Light with stable vote'),('rare_stable','Unusual with stable vote'),
                    ('very_light','Below 2.8')]:
        r = votes.loc[k]
        rows.append([label,int(r.n),int(r.correct),int(r.light),int(r.middle),int(r.heavy),r.mae])
    more = '<details><summary>How much do different listeners matter?</summary>'
    more += table('Original 0.4.6 readings. A stable range survives removing any one of the four listener ratings.',
                  ['Subset','People','Correct','Called light','Called middle','Called heavy','MAE'],rows)
    more += '<p>Subgroups overlap. Even where listener votes give a stable range, unusual combinations of resonance and weight remain difficult.</p></details>'
    return section('confidence','How reliable is a confidence percentage?',
        'We estimated how often the 0.4.6 range would be correct using the two model outputs. The calibration step used other speakers. Compare the mean forecast with the observed share. A large gap means the percentage could be misleading. The ten-room tab repeats the same 130 people.',choose('confidence046',views)+more)


def duration():
    df = READ('duration')
    rows = []
    for j,path in enumerate(MIC):
        for r in df[(df.method=='prior')&(df.mic==j)].itertuples():
            rows.append([path,r.seconds,r.start,r.middle,r.end,r.any_flip,r.mae])
    body = table('Correct estimates out of 16 for the 0.4.4 refit. A flip means at least two positions gave different ranges.',
                 ['Path','Seconds','Start','Middle','End','Any flip','MAE'],rows)
    df = READ('temporal')
    s = df[(df.target=='weight')&(df.trained_bins==300)]
    rows = [[r.method,r.test_bins/10,int(r.o_correct),int(r.s_correct),int(r.o_light),int(r.s_light),r.o_mae,r.s_mae]
            for r in s.itertuples()]
    body += '<details><summary>Inspect the five sequence models by time window</summary>'
    body += table('Maximum available prefix from first voice. Shorter files use what is available.',
                  ['Model','Cap in s','Original /130','Sim. /130','Light /18','Sim. /18','MAE','Sim. MAE'],rows)+'</details>'
    return section('time','When does a reading settle?',
        'Only 16 rated speech recordings last at least ten seconds. These windows overlap, especially in shorter files. Consistent estimates can still be wrong.',body)


def additional():
    df = READ('vowels')
    rows = []
    for name in ['same','different','different_near_pitch']:
        for path,label in [('original','Both original'),('medium','Both simulated'),('straight_sim','Only straight simulated'),
                           ('breathy_sim','Only breathy simulated')]:
            sub = df[(df.path==path)&(df.subset==name)].set_index('method')
            r = sub.loc['ridge']
            rows.append([name.replace('_',' '),label,r.n,r.reference,sub.loc['focused045','correct'],r.correct])
    body = table('Correct identification of the breathier take. Near pitch means within two semitones.',
                 ['Vowel pair','Channel','Pairs','Earlier rule','Earlier network','New regression'],rows)
    body += '<p class="note">Changing only one recording path can masquerade as breathiness. Compare takes on the same device and in the same position.</p>'
    body += '<p>On 140 large changes in an electrical measure of vocal fold contact, the separate contact model found the direction 131 times on original audio and 124 times with a simulated microphone. It did poorly when used alone to track perceived weight. Electrical contact and the time the glottis stays open are different measurements.</p>'
    return section('other','What else can we track?',
       'The breathiness test uses 20 singers, two exercises and five vowels. All training used speech. Comparisons reuse the same singers and measure intended technique.',body)


def search():
    rows = []
    for key in TARGETS:
        frame = READ(key+'-nested').set_index('method')
        for k in ['rule','ridge','medium','residual','top25unique']:
            r = frame.loc[k]
            rows.append([KEYS[key],k,r.o_rho,r.s_rho,r.o_mae,r.s_mae])
    body = '<details><summary>Explore all five specialist tasks</summary>'
    body += table('Spearman rank correlation and mean absolute error in each task’s own units',
                  ['Task','Family','Original rank','Sim. rank','Original MAE','Sim. MAE'],rows)+'</details>'
    effects = READ('factor-effects')
    rows = [[r.factor,r.setting,r.n,r.o_correct,r.s_correct,r.o_mae,r.s_mae,r.drift]
            for r in effects[effects.target=='weight'].itertuples()]
    body += '<details><summary>How preprocessing changed average speech performance</summary>'
    body += table('Averages over configurations. Repeated fits use the same 130 readings.',
                  ['Factor','Setting','Comparisons','Right','Sim. right','MAE','Sim. MAE','Mic drift'],rows)+'</details>'
    body += '<p><a href="comparisons-8910.csv">All 8,910 comparisons</a> · <a href="preprocessing-214164.csv">All 214,164 train and test combinations</a></p>'
    rows = []
    for key in TARGETS:
        trial = READ(key+'-crossnet').set_index('method')
        for setting in ['matched','crossed']:
            r = trial.loc[f'pooled_{setting}_25']
            accuracy = f'{int(r.o_correct)} / {int(r.s_correct)}' if key=='weight' else '—'
            rows.append([KEYS[key],setting,r.o_rho,r.s_rho,r.o_mae,r.s_mae,accuracy])
    body += '<details><summary>What if the network sees different processing after training?</summary>'
    body += table('Top 25 neural candidates selected on separate speakers in each fold.',
                  ['Task','Processing','Rank','Sim. rank','MAE','Sim. MAE','Weight right /130'],rows)
    body += '<p>Each of the five networks also evaluated every pair of training and test treatments within its target. The five tables contain 1,070,820 comparisons, including 4,950 matching cases already in the initial screen. Counting each task, model family and pair of input treatments once gives 1,287,954 distinct comparisons across the three searches. Many reuse the same fitted network.</p>'
    body += '<p>'+' · '.join(f'<a href="{key}-crossnet-screen.csv">{KEYS[key]} CSV</a>' for key in TARGETS)+'</p></details>'
    body += '<p class="small">The CSV tables are exploratory. Use target and configuration number together to identify a treatment. Each diagonal entry in the second table uses the same treatment for fitting and evaluation. Use the speaker-held-out tables above to compare selection procedures.</p>'
    return section('search','What did the search cover?',
        '8,910 comparisons across 990 input combinations and nine model families. A separate linear model tested 214,164 training and test combinations. The first table uses selection on other speakers. '
        'The second averages over the matched grid. Higher rank correlation and lower error are better.',body)


def main():
    css = Path(__file__).with_name('report.css').read_text(encoding='utf-8')
    content = rooms()+distributions()+channels()+direction()+calibration()+confidence()+duration()+additional()+search()
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TimbraTune · Vocal weight research 0.4.6</title><style>{css}</style></head>
<body><header><div><div class="eyebrow">TimbraTune &nbsp; / &nbsp; Offline research 0.4.6</div>
<h1>Can we trust the weight feedback?</h1>
<p>Choosing a model for the recording environment reduced mistakes in difficult rooms.
On the original recordings, the earlier blend still leads. Light voices remain the largest blind spot.</p>
<nav><a href="#rooms">Rooms</a><a href="#speech">Speech</a><a href="#mics">Microphones</a><a href="#change">Changes</a>
<a href="#confidence">Confidence</a><a href="#time">Duration</a><a href="#other">Other cues</a><a href="#search">Search</a></nav></div></header>
<main>{content}</main><footer>Research estimates only. Original recordings retain their source acoustics.
The simulated path adds frequency coloration, reflections and noise at 20 dB SNR.
<a href="../../train046/README.md">Methods and sources</a></footer></body></html>"""
    (ROOT/'report.html').write_text(html,encoding='utf-8')
    print('Wrote',ROOT/'report.html')


if __name__=='__main__':
    main()
