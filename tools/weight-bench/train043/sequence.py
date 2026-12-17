"""Paired-channel full recording models for the local GPU."""
from pathlib import Path
import sys
import time
import argparse

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
import learn as base

TRIALS = ('small', 'tilt', 'residual', 'attention', 'assisted', 'shared')


class Block(nn.Module):
    def __init__(self, width, dilation):
        super().__init__()
        self.norm = nn.LayerNorm(width)
        self.dilation = dilation
        self.conv = nn.Linear(5 * width, 2 * width)
        self.drop = nn.Dropout(.18)

    def forward(self, x, mask):
        y = self.norm(x) * mask
        # Explicit taps avoid the large workspace of some dilated CUDA kernels.
        d = self.dilation
        padded = F.pad(y, (0, 0, 2*d, 2*d))
        taps = torch.cat([padded[:, i*d:i*d+x.size(1)] for i in range(5)], dim=2)
        y = F.glu(self.conv(taps), dim=2)
        return (x + self.drop(y)) * mask


class Encoder(nn.Module):
    def __init__(self, method, aux):
        super().__init__()
        self.method = method
        small = method in ('small', 'tilt', 'shared')
        width = 48 if small else 96
        self.front = nn.Linear(80, width)
        self.blocks = nn.ModuleList(Block(width, j) for j in ((1, 2) if small else (1, 2, 4)))
        if method == 'attention':
            self.attn = nn.TransformerEncoderLayer(
                width, 4, 192, dropout=.15, activation='gelu', batch_first=True, norm_first=True)
        self.gate = nn.Linear(width, 1)
        if method == 'assisted':
            self.extra = nn.Sequential(nn.Dropout(.3), nn.Linear(aux, 64), nn.LayerNorm(64), nn.SiLU())
        self.out = nn.Sequential(nn.Linear(width*2 + (64 if method == 'assisted' else 0), 64),
                                 nn.LayerNorm(64), nn.SiLU(), nn.Dropout(.25),
                                 nn.Linear(64, 1 if method == 'shared' else 2))

    def forward(self, mel, mask, parent, side):
        n = len(side)
        if self.training and self.method != 'small':
            # Mild smooth coloration at recording level. Never warp pitch or assign
            # synthetic human weight ratings to modified vowels.
            offsets = torch.randn(n, 1, 6, device=mel.device)
            curve = F.interpolate(offsets, size=80, mode='linear', align_corners=True)
            mel = mel + .12 * curve[parent]
        x = self.front(mel) * mask
        for block in self.blocks:
            x = block(x, mask)
        if self.method == 'attention':
            x = self.attn(x, src_key_padding_mask=(mask[..., 0] == 0)) * mask
        mass = (.05 + torch.sigmoid(self.gate(x))) * mask
        w = torch.cat([(x*mass).sum(1), (x.square()*mass).sum(1), mass.sum(1)], dim=1)
        p = x.new_zeros(n, w.size(1)).index_add_(0, parent, w)
        mean, sq = (p[:, :-1]/p[:, -1:].clamp_min(.001)).chunk(2, dim=1)
        z = torch.cat([mean, (1.e-5 + (sq - mean.square()).clamp_min(0)).sqrt()], 1)
        if self.method == 'assisted':
            z = torch.cat([z, self.extra(side)], dim=1)
        return self.out(z).expand(-1, 2)


def views(d, feats, tr, device):
    mel = d['mel'].astype('f')
    mel -= mel.mean(axis=2, keepdims=True)
    mask = np.arange(96) < d['length'][:, None]
    w = base.window_ids(d, tr)
    rows = mel[w][mask[w]]
    mu, sd = rows.mean(0), rows.std(0).clip(.01)
    mel = ((mel - mu)/sd).clip(-5, 5) * mask[:, :, None]
    extra, stats = base.normalize(np.column_stack([feats['aux'], feats['cam']]), tr)
    def batch(ids):
        selected = base.window_ids(d, ids)
        parent = np.repeat(np.arange(len(ids)), d['count'][ids])
        to = lambda a: torch.as_tensor(a, device=device, dtype=torch.float32)
        return (to(mel[selected]), to(mask[selected, :, None]),
                torch.as_tensor(parent, device=device, dtype=torch.long), to(extra[ids]))
    return batch, (np.r_[mu, stats[0]], np.r_[sd, stats[1]])


def batches(d, ids, n, make):
    # Chunk by whole recordings for memory. Loss still sees every within-singer pair.
    sizes = np.cumsum(d['count'][ids])
    n = max(n, int(np.ceil(sizes[-1]/220)))
    cuts = np.searchsorted(sizes, np.arange(1, n)*sizes[-1]/n) + 1
    return [make(x) for x in np.split(ids, cuts) if len(x)]


def fit(d, feats, method, fold, seed, device, rotate):
    tr, va, test = base.partitions(d, fold, rotate=rotate)
    batch, norm = views(d, feats, tr, device)
    training = batches(d, tr, 5, batch)
    validation = batches(d, va, 2, batch)
    train, weights = base.targets(d, tr, device)
    valid, _ = base.targets(d, va, device, fit_weights=weights)
    torch.manual_seed(seed + 1009*fold)
    model = Encoder(method, training[0][-1].size(1)).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=.0012, weight_decay=.04)
    best, epoch = float('inf'), 0
    for step in range(1, 161):
        model.train()
        # First get the exact full-batch loss gradient at each output. Replay
        # chunks with identical dropout and EQ for a bounded backward pass.
        gpu = device == 'cuda'
        get = torch.cuda.get_rng_state if gpu else torch.get_rng_state
        put = torch.cuda.set_rng_state if gpu else torch.set_rng_state
        states, outputs = [], []
        with torch.no_grad():
            for chunk in training:
                states.append(get())
                outputs.append(model(*chunk))
        logits = torch.cat(outputs).requires_grad_()
        loss = base.objective(base.select(logits, train), train)
        grads = torch.autograd.grad(loss, logits)[0].split([len(o) for o in outputs])
        opt.zero_grad(set_to_none=True)
        for state, chunk, grad in zip(states, training, grads):
            put(state)
            model(*chunk).backward(grad)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 2.)
        opt.step()
        if step % 2:
            continue
        model.eval()
        with torch.no_grad():
            scores = torch.cat([model(*x) for x in validation])
            test_loss = float(base.objective(base.select(scores, valid), valid))
        if not np.isfinite(test_loss):
            raise ArithmeticError('Nonfinite validation loss')
        if test_loss < best - 1.e-5:
            checkpoint = {n: v.detach().clone() for n, v in model.state_dict().items()}
            best, epoch = test_loss, step
        if step - epoch >= 26:
            break
    model.load_state_dict(checkpoint)
    with torch.no_grad():
        pred = torch.cat([model(*x) for x in batches(d, test, 3, batch)]).sigmoid().cpu().numpy()
    return test, pred, checkpoint, norm, epoch, best


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--trials', nargs='+', choices=TRIALS, default=TRIALS)
    parser.add_argument('--seeds', type=int, default=4, choices=range(1, 5))
    parser.add_argument('--rotate', type=int, default=1, choices=range(1, 5))
    args = parser.parse_args()
    torch.set_num_threads(3)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if device == 'cuda':
        torch.cuda.set_per_process_memory_fraction(.28)
    run = base.OUT / base.key([Path(__file__), Path(base.__file__), base.CORPUS,
                               base.BASE / 'train042/app/dataset.py'])
    print('Local temporal models', device, run)
    d = base.read(base.CORPUS)
    feats = base.summaries(d)
    for seed in base.SEEDS[:args.seeds]:
        for method in args.trials:
            for k in range(5):
                folder = run / method / f'r{args.rotate}-{seed}-{k}'
                if (folder / 'out.npz').exists():
                    continue
                start = time.monotonic()
                result = fit(d, feats, method, k, seed, device, args.rotate)
                elapsed = time.monotonic() - start
                base.save_run(folder, *result, elapsed)
                print(method, seed, k, 'epoch', result[-2], 'loss %.4f  %.2fs' % (result[-1], elapsed))


if __name__ == '__main__':
    main()
