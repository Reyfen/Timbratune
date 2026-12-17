"""Private frozen WavLM features from the exact recording pairs of 0.4.2."""
from pathlib import Path
import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd
import soundfile as sf
import torch

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path[:0] = [str(BASE), str(BASE / 'train042')]
from acoustic import OUT, FS, resample
from confidence_noise import degrade, seed
from songs import clips
from pack_data import TT, DEVICES

ROOT = OUT / 'weight043'
MODEL = ROOT / 'wavlm'
CHECKSUM = '3bb273a6ace99408b50cfc81afdbb7ef2de02da2eab0234e18db608ce692fe51'


def load(device):
    os.environ['HF_HUB_OFFLINE'] = '1'
    from transformers import WavLMConfig, WavLMModel
    path = MODEL / 'model.bin'
    with path.open('rb') as f:
        assert hashlib.file_digest(f, 'sha256').hexdigest() == CHECKSUM
    config = WavLMConfig.from_json_file(str(MODEL / 'config.json'))
    net = WavLMModel(config)
    net.load_state_dict(torch.load(path, weights_only=True, map_location='cpu'), strict=True)
    net.to(device).eval()
    print('WavLM', sum(p.numel() for p in net.parameters()), device)
    return net


def inputs():
    # Speech and multi-device captures first. Never send these to a service.
    for i, name in enumerate(pd.read_csv(OUT / 'vi.tsv', sep='\t').wav_path):
        key = Path(name).stem
        x, fs = sf.read(OUT / 'libri' / Path(name).name)
        yield 264 + i*2, key, resample(x, fs, 44100), seed(key) % 4
    for i, take in enumerate(TT):
        for j, device in enumerate(DEVICES):
            key = take + '_' + device
            yield 524 + 4*i + j, key, np.memmap(OUT / 'inputs' / (key+'.pcm'), '<f8', 'r'), None
    for number in range(1, 7):
        for info, x in clips(number):
            key = info['rec_id']
            person = int(key.split('_')[0][2:])
            yield (person*6 + number-1)*2, key, x, person % 4


@torch.inference_mode()
def encode(net, samples, device):
    # Limit attention memory without dropping a tail or padding with long silence.
    x = np.asarray(samples, dtype='f')
    n = int(np.ceil(len(x) / (12*FS)))
    x = np.pad(x, (0, (-len(x)) % n), mode='edge').reshape(n, -1)
    x = (x - x.mean(1, keepdims=True)) / np.sqrt(x.var(1, keepdims=True) + 1.e-7)
    windows = []
    for i in range(0, n, 3):
        part = torch.as_tensor(x[i:i+3], device=device)
        states = net(part, output_hidden_states=True).hidden_states
        h = torch.stack(states, dim=1)
        window = torch.cat([h.mean(2), h.std(2, unbiased=False)], -1)
        windows.append(window.float().cpu().numpy())
    features = np.concatenate(windows)
    assert features.shape == (n, 13, 1536) and np.isfinite(features).all()
    return features.astype('f2')


def main():
    torch.set_num_threads(3)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.23)
    net = load(device)
    with np.load(OUT / 'kit-build/WeightLab/data/corpus.npz') as data:
        seconds = data['seconds']
    dest = ROOT / 'features'
    dest.mkdir(exist_ok=True, parents=True)
    start = time.monotonic()
    done = 0
    for i, key, x, path in inputs():
        for j in range(1 if path is None else 2):
            out = dest / f'{i+j:03d}.npy'
            if out.exists():
                continue
            assert abs(seconds[i+j] - len(x)/44100) < .001
            signal = x if not j else degrade(x, 'medium', path, key, key)
            feats = encode(net, resample(signal, 44100), device)
            with out.with_suffix('.tmp').open('wb') as f:
                np.save(f, feats)
            os.replace(out.with_suffix('.tmp'), out)
            done += 1
            if done % 10 == 0:
                print(done, 'elapsed %.1fs' % (time.monotonic()-start))
    assert all((dest / f'{i:03d}.npy').exists() for i in range(556))
    print('All 556 feature sets complete', time.monotonic()-start)


if __name__ == '__main__':
    main()
