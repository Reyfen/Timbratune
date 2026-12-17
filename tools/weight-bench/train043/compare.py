"""Private full-recording prototype. Read two WAV/FLAC files without playback."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import argparse
import subprocess

import numpy as np
from direction import supported
import pandas as pd
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import full
import learn
import controls
from represent import load, encode, resample, ROOT, OUT, FS, TT, DEVICES
from readout import kernels, solve
from hybrid_eval import calibration, residual_model, design, linear_fit, PROJ, predict, matched, analyze

NAMES = ['very light', 'light', 'middle', 'heavy', 'very heavy']


def pack():
    if not (OUT / 'camp.onnx').exists():
        raise FileNotFoundError('Prepare the local CAM++ model first')
    cam = controls.session()
    large = load('cuda' if torch.cuda.is_available() else 'cpu')
    return cam, large


def measure(x, cam, large):
    with TemporaryDirectory(dir=ROOT) as folder:
        folder = Path(folder)
        x.astype('<f8').tofile(folder / 'in.pcm')
        results = []
        for version in ('032', '040'):
            dll = OUT / version / 'probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll'
            subprocess.run(['dotnet', str(dll), str(folder), str(folder)], cwd=dll.parent, check=True)
            rows = pd.read_csv(folder / 'in.csv')
            if rows.empty:
                raise ValueError('Insufficient voiced frames')
            results.append(rows.legacy.mean())
        y = resample(x, 44100)
        dev = next(large.parameters()).device
        hidden = encode(large, y, dev).astype('f')
        previous = controls.prepare.DEST
        try:
            controls.prepare.DEST = folder
            controls.prepare.feature('in', x, controls.extract(y, cam), rows)
        finally:
            controls.prepare.DEST = previous
        with np.load(folder / 'in.npz') as data:
            mel = data['mel'].astype('f2').astype('f')
            n = len(data['aux'])
            legacy = data['cam'].copy()
            padded = np.pad(mel, ((0, n*96-len(mel)), (0, 0))).reshape(n, 96, 80)
            record = dict(y=np.array([-1]), first=np.array([0]), count=np.array([n]),
                          aux=data['aux'], cam=legacy[None], mel=padded,
                          length=np.minimum(96, len(mel)-np.arange(n)*96))
            features = learn.tabular(learn.summaries(record), 'balanced')[0]
        _, z = analyze(y, FS)
        if len(z) < 8:
            raise ValueError('Insufficient periodic speech')
        bands = z[np.linspace(0, len(z)-1, 180).astype(int), :13]
        vec = np.r_[features, hidden[:, 1:4].mean(1).mean(0), hidden[:, 0].mean(0)]
        return dict(x=vec, cam=legacy, bands=bands, semitones=12*np.median(z[:, -1]),
                    seconds=len(x)/44100, release=results[0], dev=results[1])


def range_model(x):
    # This application fit uses all rated speech. Never use it to score the rated benchmark.
    with np.load(ROOT / 'matrix.npz') as f:
        train = f['x'][:260].astype(float)
        synthetic = f['f0'].reshape(390, -1).astype(float)
    d = learn.read(learn.CORPUS)
    gram = kernels(np.vstack([train, synthetic, x]), len(train))['acoustic']
    return solve(gram, np.arange(260), d['y'][264:524], d['seconds'][264:524]>=10, 0., 1.)[:, 0]


@torch.inference_mode()
def neural(folder, x, method):
    parts = []
    x = full_feature_view(x, method)
    net = learn.Table(x.shape[1], 1).eval()
    for r in range(1, 5):
        for seed in learn.SEEDS:
            for k in range(5):
                p = folder / method / f'r{r}-{seed}-{k}'
                net.load_state_dict(torch.load(p/'model.pt', map_location='cpu', weights_only=True))
                with np.load(p/'out.npz') as f:
                    q = ((x-f['mu'])/f['sd']).clip(-5, 5)
                parts.append(net(torch.tensor(q, dtype=torch.float32))[:, 0].sigmoid().numpy())
    return np.mean(parts, axis=0)


def full_feature_view(x, method):
    if method == 'richer':
        return x[:, :-1536]
    if method == 'conv':
        return np.column_stack([x[:, :374], x[:, -1536:]])
    raise ValueError(method)


def setup(records, run):
    d = design()
    scale = calibration(d, [(0, np.arange(len(d)))]).iloc[0]
    residual = residual_model()
    w = linear_fit()[0]
    x = np.stack([r['x'] for r in records])
    main = neural(ROOT / run, x, 'richer')
    support = neural(ROOT / run, x, 'conv')
    for rec, net, check, weight in zip(records, main, support, range_model(x)):
        bands = rec['bands']
        rec['matching'] = np.column_stack([bands@w, bands@PROJ])
        rec['residual'] = rec['cam'] @ residual
        rec['net'] = net
        rec['support'] = check
        rec['weight'] = weight
    return scale


def compare(first, second, scale):
    def delta(k):
        return second[k] - first[k]
    st = delta('semitones')
    local = matched(second['matching'], first['matching']) if abs(st) <= 1 else 0.
    h = float(predict(delta('release'), local, st, delta('residual'), scale.adaptive, scale.residual))
    n = 9*delta('net')
    combined = .5*(h+n)
    check = 9*delta('support')
    agree = bool(h*n>0)
    advise = bool(supported(h,n,check))
    return dict(release=delta('release'), dev=delta('dev'), hybrid=h, neural=n,
                assisted=combined, support=check, agree=agree, advise=advise)


def private_test(run):
    records = []
    cam, large = pack()
    for take in TT:
        for mic in DEVICES:
            raw = np.memmap(OUT / 'inputs' / f'{take}_{mic}.pcm', '<f8', 'r')
            records.append(measure(raw, cam, large))
        print(len(records), 'captures')
    scale = setup(records, run)
    with np.load(ROOT / 'sections/scores-4.npz') as expected:
        for cue, key in [('net','richer'),('support','conv')]:
            gap = np.abs(np.array([r[cue] for r in records])-expected[key][:, :, 4].reshape(-1))
            print(key, 'max capture score difference', gap.max())
            assert gap.max() < .0001
    pairs = []
    for h in [4, 5]:
        for l in range(4):
            for i in range(4):
                for j in range(4):
                    pairs.append(dict(heavy=h, light=l, mic1=i, mic2=j, same=i==j,
                                      **compare(records[l*4+i], records[h*4+j], scale)))
    table = pd.DataFrame(pairs)
    table.to_csv(ROOT / 'personal-pairs.csv', index=False)
    personal = pd.DataFrame([dict(take=TT[i//4], mic=DEVICES[i%4], score=r['weight'],
                                  band=NAMES[np.digitize(r['weight'], learn.EDGES)], neural=r['net'])
                             for i, r in enumerate(records)])
    personal.to_csv(ROOT / 'personal-scores.csv', index=False, float_format='%.6f')
    for same, g in table.groupby('same'):
        print('same mic', same, 'total', len(g), 'intended direction',
              (g[['release','dev','hybrid','neural','assisted']] > 0).sum().to_dict())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('run', help='local frozen-feature run ID')
    parser.add_argument('recordings', nargs='*', type=Path)
    parser.add_argument('--private-test', action='store_true')
    args = parser.parse_args()
    torch.set_num_threads(2)
    if torch.cuda.is_available():
        torch.cuda.set_per_process_memory_fraction(.23)
    if args.private_test:
        return private_test(args.run)
    if len(args.recordings) != 2:
        parser.error('Supply two comparison files')
    for path in args.recordings:
        if not path.is_file():
            parser.error(f'Cannot find {path}')
    cam, large = pack()
    records = []
    for path in args.recordings:
        try:
            signal, fs = controls.sf.read(path, always_2d=True)
        except (OSError, RuntimeError) as error:
            parser.error(f'Cannot read {path.name}. {error}')
        if len(signal)<fs or not np.isfinite(signal).all():
            parser.error(f'Insufficient or invalid audio in {path.name}')
        try:
            records.append(measure(resample(signal.mean(1), fs, 44100), cam, large))
        except ValueError as error:
            parser.error(f'{path.name} could not be measured. {error}')
    scale = setup(records, args.run)
    print('Research only. The ranges use provisional speech listener boundaries.')
    print("Light voices are often scored as middle. A middle score does not mean you failed.")
    for i, r in enumerate(records):
        band = NAMES[np.digitize(r['weight'], learn.EDGES)]
        print(f"Take {i+1}   {r['seconds']:.1f} s   {band}   {r['weight']:.3f}")
    change = compare(*records, scale)
    if min(r['seconds'] for r in records) < 10:
        print('Short sample. Interpret cautiously.')
    if not change['agree'] or not np.isfinite(change['assisted']):
        print('Direction uncertain. The estimates disagree or there is insufficient evidence.')
    elif not change['advise']:
        print('Direction uncertain. The change is small or the pitch-controlled estimate is inconclusive.')
    else:
        direction = 'heavier' if change['assisted'] > 0 else 'lighter'
        print(f'The second take may sound {direction}. All three estimates agree on direction.')
    print('Research estimates', {k: round(float(v), 4) for k,v in change.items() if k not in ('agree','advise')})


if __name__ == '__main__':
    main()
