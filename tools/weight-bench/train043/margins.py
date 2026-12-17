"""Aggregate absolute errors, listener disagreement and raw broad-band misses."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev
from probes import stable_labels


def magnitude(y, estimate):
    error = abs(estimate-y)*6
    median, p90, p95 = np.quantile(error,[.5, .9, .95])
    return dict(n=len(error), mean=error.mean(), median=median, p90=p90, p95=p95,
                over_one=(error>1.).sum(), maximum=error.max())


def calibrated(raw, folds, y):
    # Give the historical engine a favorable comparison on rating error. Learn
    # a separate monotone affine map per microphone on other speakers alone.
    result = np.full(len(raw), np.nan)
    for k in range(5):
        use = folds!=k
        x = raw[use]-raw[use].mean()
        slope = max(0., x @ y[use] / (x @ x + 1.e-10))
        result[~use] = y[use].mean() + slope*(raw[~use]-raw[use].mean())
    assert np.isfinite(result).all()
    return result.clip(0., 1.)


def render(df, error, bands):
    panels = []
    for mic in ('Original', 'Simulated'):
        for method in ('0.3.2','0.4.3'):
            r = df[(df.method==method) & (df.input==mic)].iloc[0]
            body = ''
            for k, label in enumerate(['Correct', 'Adjacent', 'Opposite', 'Invalid']):
                count = int(r[label])
                body += f'<div class="row"><span>{label}</span><div class="bar"><i class="c{k}" style="width:{count/130:.2%}"></i></div><b>{count}</b></div>'
            panels.append(f'<section><h2>{method} · {mic}</h2><strong>{r.Correct/130:.1%}</strong> in range{body}</section>')
    def table(data):
        return data.to_html(index=False, border=0, float_format=lambda x: f'{x:.2f}')
    html = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Weight range evaluation</title>
<style>
*{box-sizing:border-box}body{max-width:980px;margin:4rem auto;background:#f6f7f9;color:#152743;font:16px/1.5 system-ui;padding:0 20px}
h1{font-size:clamp(28px,5vw,46px);letter-spacing:-.04em;margin:8px 0}h2{font-size:20px;margin-top:1.75em}
header{color:#03675d;font-weight:700;letter-spacing:.08em}p{max-width:80ch}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(345px,100%),1fr));gap:16px;margin:24px 0}
section{padding:24px;background:white;border-radius:12px;border:1px solid #dfe5eb}section h2{margin:0 0 8px}strong{font-size:30px;letter-spacing:-.03em}
.row{display:grid;gap:12px;align-items:center;grid-template-columns:80px auto 28px;margin-top:12px}.bar{height:13px;border-radius:4px;background:#edf0f5}
i{display:block;height:100%;border-radius:4px}.c0{background:#087567}.c1{background:#db9322}.c2{background:#b23845}.c3{background:#65718c}
article{overflow:auto}table{width:100%;white-space:nowrap;font-variant-numeric:tabular-nums;background:white;border-spacing:0}
td,th{padding:8px 10px;text-align:right;border-bottom:1px solid #e1e6eb}td:first-child,th:first-child{text-align:left}th{background:#172c4a;color:white}
</style><header>TIMBRATUNE · RESEARCH 0.4.3</header><h1>How often was the range right?</h1>
<p>130 different readers, each rated by four listeners on a thick–thin scale. Every panel counts the same 130 readings. The simulated microphone changes the audio while keeping the original votes.</p>
<main>""" + ''.join(panels) + """</main>
<p>Adjacent means one step off among light, middle and heavy. Opposite means light instead of heavy or the reverse. Invalid means outside the historical scale. Old ranges use the original engine cutoffs. Only 16 readings last at least ten seconds.</p>
<h2>How large was the error?</h2>
<p>Absolute distance in points on the seven-step listener scale. P90 means 90% of these readings had an error at or below that value. Each older engine gets a conversion learned on other readers for this table only. The charts above use its original ranges.</p>
<article>""" + table(error) + """</article>
<h2>When was the new score easier to trust?</h2>
<p>Groups show the predicted distance in listener points to the nearest broad range boundary. Counts describe these recordings only. Distance alone cannot assign a probability to a new take.</p>
<article>""" + table(bands) + """</article>
<p>These are exploratory estimates on reused data. A middle result can hide a genuinely light sound. The new method found just 7 of 18 light readings on the originals, and 8 on the simulation.</p></html>"""
    (ev.ROOT / 'speech.html').write_text(html, encoding='utf-8')


def main():
    d = ev.corpus()
    stable, votes = stable_labels()
    y = votes.mean(1)
    true = np.digitize(y, [.4,.6])
    folds = d['fold'][264:524:2]
    old = d['v032'][264:524].astype(float).reshape(-1, 2)
    info = pd.read_csv(ev.BASE / 'obj/vi.tsv', sep='\t')
    keys = info.wav_path.map(lambda p: Path(p).stem)
    old[:,1] = pd.read_csv(ev.BASE / 'obj/noisy_vi.csv').set_index('rec_id').loc[keys].legacy
    student = next((p[264:524].reshape(-1,2),np.clip(b[264:524].reshape(-1,2)-1,0,2))
                   for name,p,b in ev.baseline(d) if name=='042-student')
    with np.load(ev.ROOT / 'low-10/scores.npz') as data:
        latest = data['acoustic-0'][:260].reshape(-1,2)
    rows, bands, errors = [], [], []
    for m, mic in enumerate(['Original','Simulated']):
        models = {'0.3.2':old[:,m], '0.4.0':d['v040'][264+m:524:2],
                  '0.4.2':student[0][:,m], '0.4.3':latest[:,m]}
        for key, raw in models.items():
            score = raw
            if key in ('0.3.2','0.4.0'):
                decision = np.digitize(raw,[10.,12.5])
                decision[(raw < 0) | (raw >= 20)] = -1
                score = calibrated(raw, folds, y)
            else:
                decision = student[1][:,m] if key=='0.4.2' else np.digitize(raw,[.4,.6])
            errors.append(dict(method=key, input=mic, **magnitude(y, score)))
            diff = abs(true-decision)
            diff[decision<0] = 3
            hist = np.bincount(diff, minlength=4)
            assert sum(hist)==130
            rows.append(dict(method=key, input=mic, Correct=hist[0], Adjacent=hist[1],
                             Opposite=hist[2], Invalid=hist[3]))
        score = latest[:, m]
        decision = np.digitize(score, [.4,.6])
        distance = np.minimum(abs(score-.4),abs(score-.6))*6
        group = np.digitize(distance, [.2, .4])
        for i, label in enumerate(['under 0.2','0.2 to <0.4','0.4 or more']):
            use = group==i
            bands.append(dict(input=mic, distance=label, right=(true[use]==decision[use]).sum(),
                              percent=100*(true[use]==decision[use]).mean(),
                              **magnitude(y[use],score[use])))
    for name, result in [('ranges',rows), ('errors',errors), ('boundary',bands)]:
        df = pd.DataFrame(result)
        print(df.round(3).to_string(index=False))
        df.to_csv(ev.ROOT / 'low-10' / (name+'.csv'),index=False)
    render(pd.DataFrame(rows), pd.DataFrame(errors), pd.DataFrame(bands))
    other = (votes.sum(1,keepdims=True)-votes)/3
    print('Single listener vs mean of other three', magnitude(other.ravel(),votes.ravel()))
    print('Stable on removing one listener', stable.sum())
    pairs = ev.design()
    with np.load(ev.ROOT / 'cross/changes.npz') as data:
        for path in ('clean', 'medium'):
            change = (2*data['041-'+path]+data['richer-'+path]+data['recheck-'+path])/4
            print(path, 'MAE including ties', abs(change-pairs.gap.values).mean())


if __name__ == '__main__':
    main()
