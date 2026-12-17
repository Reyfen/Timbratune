"""Generate a standalone local report from aggregate outputs only, without dependencies at viewing time."""
from html import escape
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
    return section('speech','Does the range match the listeners?',
        '130 readings from different speakers. Each has four thickness ratings. The middle range contains 74 readings. '
        'Error is measured in points on the seven-step scale. Long means at least ten seconds.',body)


def channels():
    df = READ('channels')
    methods = [('032','Release'),('040','Earlier engine'),('prior','0.4.4 CPU refit'),('aug','Extra channels')]
    cols = [('correct','Correct',130),('flips','Range changed',130),('light','Light found',18),('long','Long correct',16)]
    views = []
    for key,label,n in cols:
        values = df.pivot(index='condition',columns='model',values=key).loc[df.condition.unique()]
        rows = [[c.replace('_',' ').capitalize(),*(r[k] for k,h in methods)] for c,r in values.iterrows()]
        desc = 'Lower is better' if key=='flips' else 'Higher is better'
        views.append((label,table(f'{label} of {n} · {desc}', ['Path',*[h for k,h in methods]],rows)))
    return section('mics','What changes with the microphone?',
        'All paths reuse the same listener votes. Flips count changes from each method’s own original prediction. '
        'The augmented fit adds proximity, air bursts and clipping. The headset, room and automatic gain tests use other signal changes.',
        choose('paths',views))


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
    return section('confidence','Can we tell when the reading is reliable?',
        'Each bar shows correct 0.4.4 ranges in a group of 26. The scores only rank the readings. '
        'Small groups and inconsistent ordering make a precise confidence percentage premature.',
        choose('confidenceView',options)+more)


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
    return section('search','What did the search cover?',
        '990 preprocessing combinations across nine model families. The first table uses selection on other speakers. '
        'The second averages over the matched grid. Higher rank correlation and lower error are better.',body)


def main():
    css = Path(__file__).with_name('report.css').read_text(encoding='utf-8')
    content = distributions()+channels()+direction()+confidence()+search()
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TimbraTune · Vocal weight research 0.4.6</title><style>{css}</style></head>
<body><header><div><div class="eyebrow">TimbraTune &nbsp; / &nbsp; Offline research 0.4.6</div>
<h1>Can we trust the weight feedback?</h1>
<p>Keep the 0.4.4 speech benchmark. A new comparison improves the direction of changes on songs.
The light range and voices with conflicting cues remain the main weaknesses.</p>
<nav><a href="#speech">Speech</a><a href="#mics">Microphones</a><a href="#change">Changes</a>
<a href="#confidence">Confidence</a><a href="#search">Search</a></nav></div></header>
<main>{content}</main><footer>Research estimates only. Original recordings retain their source acoustics.
The simulated path adds frequency coloration, reflections and noise at 20 dB SNR.
<a href="../../train046/README.md">Methods and sources</a></footer></body></html>"""
    (ROOT/'report.html').write_text(html,encoding='utf-8')
    print('Wrote',ROOT/'report.html')


if __name__=='__main__':
    main()
