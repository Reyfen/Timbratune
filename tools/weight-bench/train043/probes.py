"""Speech-only tests with speaker-disjoint calibration, plus direct controls."""
from pathlib import Path
import sys
import argparse

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate as ev

SPEECH = np.arange(264, 524)
PERSONAL = np.arange(524, 556)
ALL = np.r_[SPEECH, PERSONAL]
THREE = np.array([.40, .60])


def embeddings(ids):
    samples = []
    for i in ids:
        x = np.load(ev.ROOT / 'features' / f'{i:03d}.npy').astype('f')
        mean, sd = np.split(x, 2, axis=-1)
        mu = mean.mean(0)
        sigma = np.sqrt(np.maximum((sd**2 + mean**2).mean(0) - mu**2, 0))
        samples.append(np.concatenate([mu, sigma], axis=-1))
    return np.stack(samples)


def features(ids):
    with np.load(ev.KIT / 'data/corpus.npz') as data:
        first, count = data['first'][ids], data['count'][ids]
        aux, lengths = data['aux'], data['length']
        a = np.array([np.average(aux[f:f+n], axis=0, weights=lengths[f:f+n])
                      for f, n in zip(first, count)])
        a[:, 0] = np.log2(a[:, 0].clip(40))
        c = data['cam'][ids]
    h = embeddings(ids)
    return dict(pitch=a[:, :1], engine=a, cam=c, early=h[:, 1:4].mean(1),
                center=h[:, 5:9].mean(1), late=h[:, 10:].mean(1), audio=h[:, 0])


def kernel(x, train):
    # Training-fold statistics only. Equal total contribution per feature family.
    x = x.astype(float)
    z = ((x - x[train].mean(0)) / np.maximum(x[train].std(0), 1.e-5)).clip(-4, 4)
    return z @ z.T / z.shape[1]


def ridge(k, train, y, w, strength=1.):
    """Kernel ridge with paired-channel consistency and unpenalized intercept."""
    a = k[np.ix_(train, train)]
    assert np.array_equal(train[::2]+1, train[1::2])
    # Additional loss on the difference of the predictions for a paired recording.
    m = np.diag(w)
    i, j = np.arange(0, len(w), 2), np.arange(1, len(w), 2)
    m[i, i] += 1
    m[j, j] += 1
    m[i, j] -= 1
    m[j, i] -= 1
    smoother = a + strength*np.linalg.inv(m)
    rhs = np.column_stack((y, np.ones(len(w))))
    solution = np.linalg.solve(smoother, rhs)
    bias = solution[:, :-1].sum(0) / solution[:, -1].sum()
    alpha = solution[:, :-1] - solution[:, -1:] * bias
    return bias + k[:, train] @ alpha


def get_kernels(features, tr):
    ks = {key: kernel(x, tr) for key, x in features.items()}
    ks['frozen'] = (ks['early'] + ks['center'] + ks['late']) / 3
    ks['combined'] = .6*ks['frozen'] + .25*ks['cam'] + .15*ks['engine']
    return ks


def fit(k, tr, y, long, spread, balance=.0):
    b = np.digitize(y[tr], THREE)
    count = np.bincount(b, minlength=3)
    weights = (len(tr) / (3*count[b])) ** balance
    weights *= np.where(long[tr], 1., .8) * (1 - .5*spread[tr])
    weights /= weights.mean()
    # Rating and three broad regions get separate predictions.
    desired = np.column_stack([y[tr], np.eye(3)[b]])
    scores = ridge(k, tr, desired, weights)
    return scores


def stable_labels():
    t = pd.read_csv(ev.BASE / 'obj/vi.tsv', sep='\t')
    votes = (7 - t['thick-thin'].str.split('-', expand=True).astype(float).to_numpy()) / 6
    leave = (votes.sum(1, keepdims=True)-votes)/3
    decisions = np.digitize(leave, THREE)
    full = np.digitize(votes.mean(1), THREE)
    return (decisions == full[:, None]).all(1), votes


def metrics(y, score, label, long, stable):
    actual = np.digitize(y, ev.EDGES)
    true = np.clip(actual - 1, 0, 2)
    zone = np.clip(label - 1, 0, 2)
    good = true == zone
    rec = {lab: int(good[true == k].sum()) for k, lab in enumerate(['light','middle','heavy'])}
    rec.update(right=int(good.sum()), balanced=100*np.mean([good[true == k].mean() for k in range(3)]),
               false_light=int(((zone == 0) & (true > 0)).sum()),
               reverse=int((abs(zone-true) == 2).sum()), exact=int((label == actual).sum()),
               serious=int((abs(label-actual) >= 2).sum()), long=int(good[long].sum()),
               long_2off=int((abs(label-actual)[long] >= 2).sum()), mae=6*np.abs(score-y).mean(),
               stable=int(good[stable].sum()), stable_light=int(good[stable & (true == 0)].sum()),
               strong_light=int(((actual == 0) & (label == 0)).sum()),
               false_strong=int(((actual > 0) & (label == 0)).sum()))
    return rec


def run(x, d, partitions):
    y = d['y'][ALL].astype(float).round(6)
    long = d['seconds'][ALL] >= 10
    spread = d['spread'][ALL]
    total = {}
    seen = np.zeros(len(y))
    for k in range(5):
        tr = np.where((partitions != k) & (partitions >= 0))[0]
        test = np.where((partitions == k) | (partitions < 0))[0]
        assert not set(d['person'][ALL[tr]]) & set(d['person'][ALL[test]])
        seen[test] += 1
        for feat, gram in get_kernels(x, tr).items():
            for strength in [0., .5, 1.]:
                pred = fit(gram, tr, y, long, spread, strength)
                key = f'{feat}-{strength:g}'
                total.setdefault(key, np.zeros_like(pred))[test] += pred[test]
    assert (seen[:260] == 1).all() and (seen[260:] == 5).all()
    return {k: v / seen[:, None] for k, v in total.items()}


def label_rules(pred):
    rated = np.digitize(pred[:, 0], ev.EDGES)
    yield 'score', rated
    # Compare class support directly, retaining extreme bands only when the
    # continuous score and the broad decision agree.
    broad = np.argmax(pred[:, 1:], axis=1)
    yield 'class', np.where(broad == 0, np.minimum(rated, 1),
                           np.where(broad == 2, np.maximum(rated, 3), 2))


def report(preds, d, folder):
    folder.mkdir(exist_ok=True, parents=True)
    y = d['y'][ALL].astype(float).round(6)
    long = d['seconds'][ALL] >= 10
    stable, votes = stable_labels()
    assert np.allclose(votes.mean(1), y[:260:2])
    rows = []
    for name, pred in preds.items():
        for rule, chosen in label_rules(pred):
            flip = np.sum(np.clip(chosen[:260:2], 1, 3) != np.clip(chosen[1:260:2], 1, 3))
            for mic in range(2):
                use = np.arange(mic, 260, 2)
                rows.append(dict(model=name, rule=rule, mic=mic, flips=flip,
                                 **metrics(y[use], pred[use, 0], chosen[use], long[use], stable)))
    df = pd.DataFrame(rows)
    df.to_csv(folder / 'speech.csv', index=False, float_format='%.6f')
    np.savez(folder / 'predictions.npz', **preds)
    print(df.query('mic == 0').sort_values(['balanced', 'mae'], ascending=[False, True])
          .head(10).round(2).to_string(index=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repeats', type=int, default=1)
    args = parser.parse_args()
    d = ev.corpus()
    x = features(ALL)
    rng = np.random.default_rng(43300)
    total = {}
    for trial in range(args.repeats):
        fold = d['fold'][ALL].copy()
        if trial:
            fold[:260] = np.repeat(rng.permutation(np.arange(130) % 5), 2)
        pred = run(x, d, fold)
        for key, p in pred.items():
            total[key] = total.get(key, 0.) + p / args.repeats
    report(total, d, ev.ROOT / f'probes-{args.repeats}')


if __name__ == '__main__':
    main()
