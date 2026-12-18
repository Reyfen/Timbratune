"""Offline figures, sensitivity checks and results for the 0.4.7 continuous penalty panel."""
import html
import json
import numpy as np
import pandas as pd
from panel47 import OUT, KEEP, LEVELS, REMOVED, objective, load
from evaluate47 import GRADE

OLD = 'earlier/046'
NEW = 'cross/light-net/5/1'
EVEN = 'cross/equal/5/1'
REVERSE = 'cross/light-kernel/5/1'
BASE = 'pair/ordinary/1-1'
MAIN = 'pair/ordinary/5-5'
DENSE = 'pair/density/5-5'
SPLIT = 'feature/n-h-density~k-a-density/2-5'
FOCUS = 'specialist/n-h-density~k-a-density/5-5'
CROSS = [f'cross/light-net/{a}/1' for a in LEVELS]
LABELS = {
    OLD:'0.4.6 refit', 'earlier/044':'0.4.4-style refit', BASE:'Ordinary 1×', MAIN:'Ordinary 5×',
    DENSE:'Density 5×', SPLIT:'Two methods 2× / 5×', FOCUS:'Focused heads 5×',
    EVEN:'Even blend 5×', REVERSE:'Reverse split 5×', 'nested/paired-equal':'Equal penalties',
    'nested/paired-grid':'Independent penalties', 'nested/shared':'Single method search',
    'nested/split':'Two methods search',
    **{k:f'Neural light side {a}×' for k,a in zip(CROSS,LEVELS)}}


def read():
    df = pd.concat([pd.read_csv(OUT/f'{key}.csv').set_index('id') for key in ['results','cross']])
    p,rep,external = {},{},{}
    for file in ['predictions','cross']:
        with np.load(OUT/f'{file}.npz') as raw:
            y,long = raw['y'],raw['long']
            assert np.array_equal(raw['kept'],KEEP)
            for out,tag in [(p,'pred'),(rep,'by_rep'),(external,'replay')]:
                out.update(zip(raw['names'],raw[tag]))
    return df,p,rep,external,y,long


def summary(df,p,rep,external,y,long):
    draws = np.random.default_rng(4705)
    groups = {'all':np.ones_like(y,bool),'light':y<3.4,'medium':(y>=3.4)&(y<4.6),
              'heavy':y>=4.6,'long':long}
    keys = list(LABELS)
    a = np.stack([p[key][:,:2] for key in keys])
    mae = abs(a-y[None,:,None]).mean(-1)
    cost = objective(a,y[None,:,None],GRADE).mean(-1)
    mic = abs(a[...,1]-a[...,0])
    records = []
    for group,mask in groups.items():
        n = mask.sum()
        samp = draws.multinomial(n,np.ones(n)/n,size=20000)/n
        for what,metric in [('cost',cost),('mae',mae),('gap',mic)]:
            mu = metric[:,mask]
            stats = mu@samp.T
            for i,key in enumerate(keys):
                for j,ref in enumerate(keys):
                    if i==j:
                        continue
                    lo,hi = np.quantile(stats[i]-stats[j],[.025,.975])
                    d = mu[i]-mu[j]
                    records.append((key,ref,group,what,n,d.mean(),lo,hi,(d<0).sum(),(d>0).sum()))
    cols = ['id','baseline','group','what','n','delta','low','high','better','worse']
    ci = pd.DataFrame(records,columns=cols)
    ci.to_csv(OUT/'paired.csv',index=False)
    grid = df[df.kind=='base'].copy()
    assert len(grid)==320
    table = grid.groupby('light')[['cost','mae','light_mae','mid_mae','heavy_mae','long_mae','inward',
                                    'clean_light','mic_light','mic_gap','big']].mean()
    for metric in ('cost','mae','light_mae','mid_mae','heavy_mae','long_mae'):
        m = grid.pivot(index='model',columns='light',values=metric)
        table['won_'+metric] = m.idxmin(axis=1).value_counts().reindex(LEVELS,fill_value=0)
        table['beat_1_'+metric] = (m.values<m[[1]].values).sum(0)
    table.index.name = 'ratio'
    table.to_csv(OUT/'ratios.csv')
    # Average cost at each preference in turn. Hold the evaluation rule constant within each column.
    votes,_ = load()
    rows = []
    for key in keys:
        v = p[key][:,:2]
        r = rep[key]
        targets = (votes[KEEP].sum(1,keepdims=True)-votes[KEEP])/3
        leave = objective(v[:,:,None],targets[:,None,:],GRADE).mean()
        l = np.stack([objective(r,y[None,:,None],GRADE).mean((1,2)),
                      abs(r-y[None,:,None]).mean((1,2))])
        tests = [objective(v,y[:,None],(x,x,0)).mean() for x in LEVELS]
        rows.append((key,*tests,leave,*l.mean(1),l[0].min(),l[0].max()))
    sensitivity = pd.DataFrame(rows,columns=['id','grade1','grade2','grade3','grade5','drop_vote',
                                              'repeat_cost','repeat_mae','min','max']).set_index('id')
    sensitivity.to_csv(OUT/'sensitivity.csv')
    # The five flagged speakers never enter the above comparisons.
    records = []
    for key in keys:
        held = external[key][:-84].reshape(5,52)
        for i,v in zip(REMOVED,held):
            records.append((key,f'R{i+1:03d}',votes[i].mean(),*v[:2]))
    pd.DataFrame(records,columns=['id','code','reference','original','mic']).to_csv(
        OUT/'excluded.csv',index=False)
    return table,ci,sensitivity


def esc(x):
    return html.escape(str(x),quote=True)


def table(headers,rows):
    h = ''.join(f'<th scope="col">{esc(v)}</th>' for v in headers)
    body = []
    for key,*row in rows:
        t = ''.join(f'<td>{esc(v)}</td>' for v in row)
        body.append(f'<tr><th scope="row">{esc(key)}</th>{t}</tr>')
    return '<div class="scroll"><table><thead><tr>'+h+'</tr></thead><tbody>'+''.join(body)+'</tbody></table></div>'


def stats(df,keys,names):
    data = []
    for k in keys:
        d = df.loc[k]
        values = [f'{d[f]:.3f}' if f not in ('big','wide','overshot','flipped','pulled','clean_steps','mic_steps')
                  else str(int(d[f])) for f in names]
        data.append([LABELS[k],*values])
    return table(['Method',*names.values()],data)


STYLE = """
*{box-sizing:border-box}body{margin:0;color:#1d333e;background:#f6f7f3;font:16px/1.53 "Segoe UI",sans-serif}
main{width:min(1140px,96%);margin:0 auto;padding:2rem 1rem 5rem}header{padding:1.75rem 0 1.2rem}
h1,h2,h3{letter-spacing:-.03em;line-height:1.15;text-wrap:balance;margin:.6em 0}
h1{font-size:clamp(2rem,4vw,3.55rem);max-width:22em}h2{font-size:1.63rem}h3{font-size:1.18rem}
p{max-width:87ch}a{color:#006864;text-underline-offset:3px}nav{display:flex;flex-wrap:wrap;gap:8px 20px}
section{padding:1.3rem 0 1.6rem;border-top:1px solid #c9d6d3}.eyebrow{letter-spacing:.13em;color:#12695d;font-weight:700;font-size:.81rem}
.scroll{overflow-x:auto;background:white;border-radius:8px;margin:.9rem 0}table{width:100%;border-spacing:0;font:14px/1.4 "Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
td,th{padding:.69em .83em;text-align:right;white-space:nowrap;border-bottom:1px solid #e3ebe9}
th:first-child{text-align:left;position:sticky;left:0;background:#fff}thead th,thead th:first-child{background:#e6eeed;color:#365460}
tbody tr:hover>*{background:#edf6f5}code{font-size:.87em;overflow-wrap:anywhere}
.big{font-size:1.2rem}.muted,small{font-size:.91rem;color:#475f67}.graph{background:white;border-radius:8px;padding:1rem}
select{font:inherit;color:inherit;background:white;border:1px solid #789793;border-radius:6px;padding:.32em;max-width:100%}
label{display:inline-block;margin:.3rem .8rem .3rem 0;font-size:.92em}svg{display:block;width:100%;max-width:570px}
text{font-family:"Segoe UI",sans-serif;font-size:13px;fill:#37505b}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px}
details{margin-top:1em}summary{cursor:pointer;color:#006864;font-weight:600}.swatch{font-weight:bold}
@media(max-width:780px){main{padding:.7rem}.grid{grid-template-columns:1fr}th:first-child{position:static}}
@media print{body{background:white}.scroll{overflow:visible}table{font-size:10px}tr,.graph{break-inside:avoid}nav{display:none}}
"""


def cloud(p,y,long):
    # Draw once per model and condition. No speaker audio or file paths embedded.
    payload = {'y':y.tolist(),'duration':long.astype(int).tolist(),'codes':[f'R{i+1:03d}' for i in KEEP],
               'scores':{LABELS[k]:p[k][:,:2].round(5).tolist() for k in LABELS}}
    def choose(key,default):
        return f'<select id="{key}">' + ''.join(
            '<option'+(' selected' if name==default else '')+'>'+esc(label)+'</option>'
            for name,label in LABELS.items())+'</select>'
    return """<div class="graph">
    <label>First estimate """+choose('first',OLD)+"""</label>
    <label>Second estimate """+choose('second',NEW)+"""</label>
    <label>Recordings <select id="duration"><option>All 125</option><option>14 long</option><option>111 shorter</option></select></label>
    <div class="grid"><div id="a"></div><div id="b"></div></div>
    <small>Each dot represents one recording. Hover for the speaker code and both scores. The diagonal marks exact agreement.
    Vertical stripes near the center mean the model gives similar estimates to different voices. The shaded band is ±0.125 points.</small></div>
    <script id="data" type="application/json">"""+json.dumps(payload,separators=(',',':'))+"""</script>
    <script>
    const data=JSON.parse(document.getElementById('data').textContent);
    const el=id=>document.getElementById(id);
    function draw(id,key){
      const name=el(key).value, subset=el('duration').selectedIndex;
      const X=x=>54+(x-1)*70, Y=y=>446-(y-1)*70;
      let s='<svg viewBox="0 0 505 505" role="img" aria-label="Continuous ratings by speaker">';
      for(let i=1;i<=7;i++){
        s+='<path stroke="#e1e9e9" d="M54 '+Y(i)+'h420M'+X(i)+' 26v420"/>';
        s+='<text x="'+X(i)+'" y="467" text-anchor="middle">'+i+'</text>';
        s+='<text x="40" y="'+(Y(i)+5)+'" text-anchor="end">'+i+'</text>';
      }
      s+='<path d="M54 446L474 26" stroke="#e2ece4" stroke-width="12.37"/><path d="M54 446L474 26" stroke="#69897f" stroke-dasharray="4 4"/>';
      s+='<text x="264" y="493" text-anchor="middle">Model estimate · light to heavy</text>';
      s+='<text transform="translate(16 236) rotate(-90)" text-anchor="middle">Listener mean · light to heavy</text>';
      let n=0,total=0,big=0;
      data.scores[name].forEach((v,i)=>{
        if(subset && data.duration[i]!==2-subset)return;
        const y=data.y[i],x=v[el(id+'path').selectedIndex],d=x-y;
        const c=Math.abs(d)>1?'#bd4728':'#006e74';
        s+='<circle cx="'+X(x)+'" cy="'+Y(y)+'" r="4.3" fill="'+c+'" fill-opacity=".64" stroke="white" stroke-width=".6"><title>'+data.codes[i]+' · listeners '+y.toFixed(2)+' · estimate '+x.toFixed(2)+'</title></circle>';
        n++;total+=Math.abs(d);big+=Math.abs(d)>1;
      });
      el(id+'plot').innerHTML=s+'</svg>';
      el(id+'score').textContent=name+' · '+(total/n).toFixed(3)+' mean error · '+big+' over 1 point';
    }
    for(const id of ['a','b'])el(id).innerHTML='<label>Channel <select id="'+id+'path"><option>Original</option><option>Simulated mic</option></select></label><div id="'+id+'score" class="muted"></div><div id="'+id+'plot"></div>';
    function redraw(){draw('a','first');draw('b','second')}
    document.querySelectorAll('select').forEach(e=>e.addEventListener('change',redraw));redraw()
    </script>"""


def report():
    df,p,rep,external,y,long = read()
    grid,ci,sens = summary(df,p,rep,external,y,long)
    assert (len(y),sum(y<3.4),sum(y>=4.6),long.sum())==(125,16,37,14)
    def score(key,metric):
        return df.loc[key,metric]
    def delta(key,metric='cost'):
        return 100*(1-score(key,metric)/score(OLD,metric))
    def section(tag,heading,body):
        return f'<section id="{tag}"><h2>{heading}</h2>{body}</section>'
    page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>TimbraTune · Weight penalties and separate estimators</title><style>{STYLE}</style><body><main>
    <header><div class="eyebrow">TIMBRATUNE &nbsp; / &nbsp; WEIGHT RESEARCH &nbsp; / &nbsp; 0.4.7</div>
    <h1>A stronger penalty helps voices near the edges. Medium voices pay a price.</h1>
    <p class="big">Compared with the matched 0.4.6 refit, the 5× neural-light approach reduced the agreed cost by
    <b>{delta(NEW):.1f}%</b> and average absolute error by <b>{delta(NEW,'mae'):.1f}%</b>.
    Errors larger than one point fell from {int(score(OLD,'big'))} to {int(score(NEW,'big'))} of 250 readings.
    The gain was stronger for heavy voices than for light ones.</p>
    <p>These are results from development data. Each speaker contributes one recording and a simulated microphone copy.
    The original votes are unchanged. The five flagged speakers stayed out of every fit and every choice.</p>
    <nav><a href="#points">Recording plots</a><a href="#ratios">Four penalties</a><a href="#split">Separate estimators</a>
    <a href="#edges">Direction</a><a href="#mic">Microphone</a><a href="#uncertain">Uncertainty</a><a href="#files">Files</a></nav></header>"""
    main = [OLD,*CROSS,EVEN,REVERSE,DENSE,FOCUS]
    page += section('points','Compare the same recordings',cloud(p,y,long)+"""
    <p><span style="color:#bd4728" class="swatch">Orange</span> marks errors over one point.
    For a listener score below 4, a dot to the right of the diagonal means the model heard a heavier voice.
    Above 4, dots to the left show the pull toward medium. The axes use the full 1–7 scale.</p>""")
    cols = dict(cost='Cost ↓',mae='All',light_mae='Light',mid_mae='Medium',heavy_mae='Heavy',long_mae='≥10 s',big='Over 1')
    page += section('ratios','What changes when only the penalty changes?',"""
    <p>Each of the 80 base designs used the same speakers and matched initializations at 1×, 2×, 3× and 5×.
    Here each configuration counts once, including weak models. Lower is better. Error columns show mean absolute distance
    from the four-listener mean on a 1–7 scale. Cost scores every method with the same 3× preference.</p>""" +
    table(['Train','Cost','All','Light','Medium','Heavy','≥10 s','Best cost / 80','Best light / 80'],[
        [f'{a}×',*[f'{grid.loc[a,k]:.4f}' for k in ['cost','mae','light_mae','mid_mae','heavy_mae','long_mae']],
         int(grid.loc[a,'won_cost']),int(grid.loc[a,'won_light_mae'])] for a in LEVELS])+
    """<p>5× beat 1× on light-voice error in 79 designs and on heavy-voice error in 65. All 80 lost accuracy on medium
    voices and improved on the small long subset. These designs share the same 125 speakers. Counting wins shows consistency
    across designs without adding independent listener evidence.</p>
    <h3>Controlled comparison with the same two estimators</h3>
    <p>Ordinary blends the acoustic kernel and harmonic neural network evenly. Density uses the same blend
    and gives more influence to uncommon listener scores. Both use a small duration adjustment.</p>"""+
    table(['Training rule',*cols.values()],[
        [f'{rule.title()} {a}×',*[f'{score(f"pair/{rule}/{a}-{a}",k):.3f}' if k!='big' else
        int(score(f"pair/{rule}/{a}-{a}",k)) for k in cols]] for rule in ['ordinary','density','duration'] for a in LEVELS])+
    """<p>The ordinary 5× blend improved cost over ordinary 1×, yet remained worse on light voices than 0.4.6.
    Density weighting already pushes the model outward, so adding a large penalty helps less.
    The duration variant gives extra weight to longer takes.</p>""")
    page += section('split','Which estimator should have more influence?',"""
    <p>The follow-up paired each of 47 neural configurations with each of 33 kernels. A general estimate smoothly
    shifts influence around 4. We checked neural emphasis on the light side, the reverse, and an even blend.
    For each strategy and penalty we picked the pair with the lowest cost on the inner speakers and evaluated it on different
    speakers. The model can change between folds. No inference step receives a listener score.</p>"""+
    stats(df,main,cols)+"""
    <p><b>The neural light side scored better than the reverse at every common penalty.</b> At 5× the even blend did better on long
    takes. Only 14 recordings last at least ten seconds, including two light ones. Focused heads are a separate fixed test.
    The harmonic network learned more from light voices and the broad kernel more from heavy voices, while both saw
    counterexamples. This reduced light error further and increased medium error.</p>
    <h3>Independent light and heavy penalties</h3>"""+
    stats(df,['nested/paired-equal','nested/paired-grid','nested/shared','nested/split',SPLIT],cols)+"""
    <p>The first two rows compare matching penalties with all 16 penalty combinations on the ordinary and density blends.
    Freeing the two ratios brought no clear gain. The next two rows use broader searches. The final row is a retrospective
    example with 2× on the harmonic network and 5× on the acoustic kernel. It had low absolute error, but selecting it
    after comparing scores makes its apparent advantage optimistic.</p>
    <p>The 74,448 combinations per fold reuse trained components. They comprise 47 × 33 model pairs, 16 penalty pairs
    and three blending rules. Full-data checkpoints are separate from the held-out results. The 5× neural-light rule picked
    a 51-input network with 16 and 8 hidden units, plus the 374-input acoustic kernel with regularization 0.3 for its full fit.
    Its gate also uses a 1× density blend. The neural and kernel split was explored after the initial grid.</p>""")
    page += section('edges','How often does the estimate go too far?',"""
    <p>The 16 light and 37 heavy speakers give 106 readings across the two channels. Count an inward or outward error
    beyond ±0.125. A large overshoot exceeds 0.5 points outward. Crossings include landing on 4 or moving past it.</p>"""+
    stats(df,[OLD,BASE,MAIN,*CROSS,EVEN,DENSE,FOCUS],dict(light_bias='Light pull',heavy_bias='Heavy pull',
          pulled='Inward',overshot='Outward',wide='Large overshoots',flipped='Crossings'))+"""
    <p>Pull is mean signed error toward the center in points. Positive values mean the estimates still lean inward on average.
    The following counts are diagnostics only. Light is below 3.4 and heavy begins at 4.6. A difference of 0.01 across
    a cutoff has no special role in the new training loss.</p>"""+
    table(['Method','Light / 16','Heavy / 37','Medium → light / 72','Medium → heavy / 72'],[
        [LABELS[k],*[f"{int(score(k,'clean_'+v))} / {int(score(k,'mic_'+v))}" for v in ['light','heavy','false_l','false_h']]]
        for k in main])+'<p class="muted">Each cell shows original / simulated mic. The false calls help explain why a stronger outward preference can mislead someone practicing a medium voice.</p>')

    page += section('mic','Channel and same-speaker checks',"""
    <p>Original and simulated mic columns give mean absolute error. Mic gap compares the two predictions on the same take.
    Room and angle columns give 3× cost across ten room responses and eighteen measured mic configurations.
    These are virtual changes to a recording. The same listener scores apply to each copy.</p>"""+
    stats(df,main,dict(clean_mae='Original',mic_mae='Sim. mic',mic_gap='Mic gap',room_cost='Rooms',angle_cost='Angles',
                       close='Proximity Δ',pop='Air burst Δ'))+"""
    <p>Proximity and air burst columns show mean absolute shift against unmodified speech.
    Pitch and tract edits below compare against a resynthesized control. Smaller changes suggest less sensitivity.
    A synthetic edit can itself alter perceived weight.</p>"""+
    stats(df,main,dict(moved_pitch='Pitch Δ',moved_tract='Tract Δ',clean_steps='Steps / 12',mic_steps='Mic / 12',
                       weight_step='Weight',pitch_step='Pitch',size_step='Size'))+"""
    <p>Three external voice teachers supplied two short examples each with two intended weight increases per phrase.
    Steps count changes in the intended direction. The final three columns are the median signed weight change
    and median absolute movement on pitch-only and resonance-only steps. These examples are very short and have
    no independent weight ratings. The full-data models scored them after selection.</p>""")
    def interval(k,base,group,what):
        item = ci[(ci.id==k)&(ci.baseline==base)&(ci.group==group)&(ci.what==what)].iloc[0]
        return [f'{item.delta:+.4f}',f'{item.low:+.4f} to {item.high:+.4f}',int(item.better),int(item.worse)]
    rows = [('Ordinary 5× vs 1×',MAIN,BASE,'all','cost'),
            ('Neural light 5× vs 1×',NEW,CROSS[0],'all','cost'),
            ('Neural light 5× vs even 5×',NEW,EVEN,'all','cost')]
    rows += [('5× vs 0.4.6',NEW,OLD,group,what) for group,what in [('all','cost'),('all','mae'),('all','gap'),
             ('light','mae'),('medium','mae'),('heavy','mae'),('long','mae')]]
    page += section('uncertain','How much could the answer change?',"""
    <p>Each row gives the difference in the first method minus the second. Negative favors the first. The last seven rows
    use the neural light side. The interval resamples 125 speakers 20,000 times, or the indicated subset, keeping both
    recordings together. Better and worse count speakers, omitting ties.</p>"""+
    table(['Comparison','Subset','Metric','Difference','95% interval','Better','Worse'],[
        [label,group,what,*interval(k,base,group,what)] for label,k,base,group,what in rows])+"""
    <p>These intervals describe the speakers we sampled. They omit the uncertainty from choosing a strategy after
    many comparisons and from retraining on a new corpus. The data support lower preference cost and a smaller mic
    gap than 0.4.6. A clear overall absolute-error win and a clear 5× win over 1× within the split method remain uncertain.</p>
    <details><summary>Different grading preferences, listener disagreement and repeat variability</summary>
    <p>Read down each column. Each grade uses the same ratio for all candidates. Drop one scores against each
    three-listener mean, then averages. The last columns give mean, minimum and maximum cost across the ten separate
    repetitions before averaging predictions. The main tables score the average prediction for each speaker.</p>"""+
    stats(sens,main,dict(grade1='1× grade',grade2='2×',grade3='3×',grade5='5×',drop_vote='Drop one',
                         repeat_cost='Repeat mean',min='Min',max='Max'))+'</details>')
    held = pd.read_csv(OUT/'excluded.csv')
    page += section('files','Exclusions, method and full results',"""
    <p>R019, R024, R041, R047 and R056 represent 5 of 130 speakers (3.85%).
    We kept their four votes and excluded their channel copies, data transformations and ratings from training,
    normalization, microphone routing and method selection. The table shows the full-data 5× neural-light prediction.
    These five were flagged using earlier results. Their errors cannot establish which listener labels are wrong.</p>"""+
    table(['Speaker','Listener mean','Original','Simulated mic'],[
        [r.code,f'{r.reference:.2f}',f'{r.original:.3f}',f'{r.mic:.3f}'] for r in held[held.id==NEW].itertuples()])+"""
    <p>The reference is the mean of four reversed LibriTTS-VI thickness ratings. These ratings partly reflect resonance.
    They cannot fully isolate the source weight a voice coach might hear. We used 10 repetitions of five speaker
    folds. Each test group had 25 speakers. Method selection used only the other 100, with four inner folds
    trained on 75. Both 0.4.6 and the general 0.4.4-style arm were refit on the same splits.</p>
    <p>At 5×, for a listener mean of 3, predicting 3.5 costs five times as much as predicting 2.5. Both are errors.
    The ratio tapers to 1 at neutral. Errors within ±0.125 have zero cost. The scale of the cost is arbitrary and
    a percentage reduction does not measure the percentage of people classified correctly.</p>
    <nav><a href="ratios.csv">80-design summary</a><a href="results.csv">All fixed and nested scores</a>
    <a href="cross.csv">30 pairing rules</a><a href="cross-picks.csv">Pair choices</a>
    <a href="paired.csv">Paired intervals</a><a href="sensitivity.csv">Grading checks</a>
    <a href="excluded.csv">Held-aside predictions</a><a href="../study/index.html">Spectrogram study</a></nav>""")
    page += '</main></body></html>'
    (OUT/'index.html').write_text(page,encoding='utf-8')
    print(OUT/'index.html',len(page),'characters')


if __name__=='__main__':
    report()
