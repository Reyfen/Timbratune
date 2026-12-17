"""Same recording under interventions. Use only locally trained checkpoints."""
from pathlib import Path
import sys
import argparse
import csv

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn
import sequence

CASES = ('clean', 'words', 'medium', 'close', 'pops', 'resynth', 'low', 'high', 'softer', 'brighter')


def bundle(shifted=False):
    x = []
    valid = []
    people = range(130) if shifted else range(71, 108)
    labels = ('base', 'down', 'up') if shifted else CASES
    for person in people:
        folder = ('interventions/%03d' if shifted else 'controls/%d') % person
        group = []
        for case in labels:
            with np.load(learn.OUT / folder / (case+'.npz')) as file:
                if 'missing' not in file:
                    group.append({k: file[k] for k in file.files})
        if len(group) == len(labels):
            valid.append(person)
            x.extend(group)
    keys = ('legacy','seconds','cam') if shifted else ('v032','legacy','seconds','hz','cam')
    result = {k: np.array([a[k] for a in x]) for k in keys}
    result['speakers'] = np.array(valid)
    result['aux'] = np.vstack([v['aux'] for v in x])
    count = result['count'] = np.array([len(v['aux']) for v in x])
    result['first'] = np.cumsum(count) - count
    mel = np.zeros((count.sum(), 96, 80), 'f')
    length = []
    for i, v in enumerate(x):
        for j in range(count[i]):
            chunk = v['mel'][j*96:(j+1)*96]
            length.append(len(chunk))
            mel[result['first'][i]+j, :len(chunk)] = chunk
    result.update(mel=mel, length=np.array(length), y=np.full(len(x), -1.))
    assert (shifted or min(result['seconds']) >= 10) and all(np.isfinite(v).all() for v in result.values())
    return result


@torch.inference_mode()
def predict(folder, d, features):
    predictions = []
    for seed in learn.SEEDS:
        runs = [folder / f'r1-{seed}-{k}' for k in range(5)]
        if not all((p / 'out.npz').exists() for p in runs):
            continue
        for run in runs:
            state = torch.load(run / 'model.pt', map_location='cpu', weights_only=True)
            with np.load(run / 'out.npz') as data:
                mu, sd = data['mu'], data['sd']
            method = folder.name
            to = lambda x: torch.as_tensor(x, dtype=torch.float32)
            if method in learn.TRIALS:
                x = learn.tabular(features, method)
                model = learn.Table(x.shape[1], 1 if method in ('balanced', 'pooled', 'speech') else 2,
                                    method == 'linear')
                model.load_state_dict(state)
                model.eval()
                logits = model(to(((x - mu)/sd).clip(-5, 5)))
            else:
                extra = np.column_stack((features['aux'], features['cam']))
                side = to(((extra-mu[80:])/sd[80:]).clip(-5, 5))
                mel = d['mel']-d['mel'].mean(axis=2, keepdims=True)
                mask = to(np.arange(96) < d['length'][:, None])[:, :, None]
                mel = to(((mel-mu[:80])/sd[:80]).clip(-5, 5))*mask
                model = sequence.Encoder(method, extra.shape[1])
                model.load_state_dict(state)
                model.eval()
                out = []
                for idx in np.array_split(np.arange(len(extra)), 6):
                    w = learn.window_ids(d, idx)
                    parent = torch.tensor(np.repeat(np.arange(len(idx)), d['count'][idx]))
                    out.append(model(mel[w], mask[w], parent, side[idx]))
                logits = torch.cat(out)
            predictions.append(logits[:, -1].sigmoid().numpy())
    if not predictions:
        return None
    return np.mean(predictions, axis=0)


def summarize(name, pred, raw=False):
    pred = pred.reshape(-1, len(CASES))
    zones = np.digitize(pred, [10, 12.5] if raw else [.40, .60])
    for i, case in enumerate(CASES[1:], 1):
        ref = CASES.index('resynth') if case in ('low', 'high') else 0
        change = pred[:, i]-pred[:, ref]
        yield dict(model=name, case=case, n=len(change), changed=int((zones[:, i] != zones[:, ref]).sum()),
                   reversed=int((abs(zones[:, i] - zones[:, ref]) == 2).sum()),
                   signed_median=np.median(change), median=np.median(abs(change)),
                   p90=np.percentile(abs(change), 90), increased=int((change > 0).sum()))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('runs', nargs='+')
    args = parser.parse_args()
    torch.set_num_threads(2)
    d = bundle()
    features = learn.summaries(d)
    scores = {'032': d['v032'], '040': d['legacy']}
    for run in args.runs:
        for folder in sorted((learn.OUT / run).iterdir()):
            if folder.name not in (*learn.TRIALS, *sequence.TRIALS):
                continue
            result = predict(folder, d, features)
            if result is not None:
                scores[folder.name] = result
    rows = [r for name, pred in scores.items() for r in summarize(name, pred, name in ('032','040'))]
    with (learn.OUT / 'controls/changes.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    np.savez(learn.OUT / 'controls/estimates.npz', hz=d['hz'], **scores)
    print('Speakers', len(d['hz'])//len(CASES), 'min/max seconds', min(d['seconds']), max(d['seconds']))
    print('Cases', CASES[1:])
    for name in scores:
        print(name, [r['changed'] for r in rows if r['model'] == name])


if __name__ == '__main__':
    main()
