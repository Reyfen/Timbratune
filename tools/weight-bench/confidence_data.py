"""Paired four-second inputs for the frozen v0.3.2 saved-card and matched prototype."""
from itertools import combinations
from tempfile import TemporaryDirectory
from pathlib import Path
import subprocess
import numpy as np
import pandas as pd
from acoustic import OUT, resample
from calibrate import DEVICES, take_names
from guard import train_guard
from vowels import linear_fit
from vowel_data import rows
from compare_attempts import frames, inspect
from repeatability import score

TAKES = [k for k in take_names() if k.startswith("owner_")]
DEST = OUT / "confidence032"


def samples():
    for take in TAKES:
        for mic in DEVICES:
            x = np.memmap(OUT / "inputs" / f"{take}_{mic}.pcm", "<f8", "r")
            start = np.argmax(abs(x) > .08 * abs(x).max())
            for i in range(8):
                y = x[start + 176400*i:start + 176400*(i+1)]
                assert len(y) == 176400 and not inspect(y, 44100)
                yield f"{take}_{mic}_{i}", y


def replay():
    DEST.mkdir(exist_ok=True)
    runner = OUT / "032/probe/bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll"
    with TemporaryDirectory(dir=OUT) as tmp:
        pending = []
        for key, x in samples():
            if not (DEST / f"{key}.csv").exists():
                x.tofile(Path(tmp) / f"{key}.pcm")
                pending.append(key)
        if pending:
            print("Replaying", len(pending), "through .32", flush=True)
            subprocess.run(["dotnet", runner, tmp, DEST], cwd=runner.parent, check=True)


def extract():
    replay()
    w = linear_fit()[0]
    reg = train_guard(rows("jumps"), w)
    pool = {}
    for key, x in samples():
        raw = pd.read_csv(DEST / f"{key}.csv")
        assert len(raw) and np.isfinite(raw.legacy).all()
        parts = [frames(part, w, reg) for part in np.split(resample(x, 44100), 2)]
        pool[key] = (raw.legacy.mean(), np.vstack(parts))
    result = []
    for a, b in combinations(TAKES, 2):
        for mic in DEVICES:
            for i in range(8):
                u, x = pool[f"{a}_{mic}_{i}"]
                v, y = pool[f"{b}_{mic}_{i}"]
                delta, old = score(x, y)
                result.append((a, b, mic, i, u - v, delta, old))
    df = pd.DataFrame(result, columns=["a","b","mic","section","release","matched","previous_vote"])
    assert len(df) == 480 and df.previous_vote.abs().sum() == 61
    assert np.isfinite(df[["matched","release"]]).all().all()
    df.to_csv(OUT / "confidence_pairs.csv", index=False)
    print("Paired rows", len(df), "previous alerts", int(df.previous_vote.abs().sum()))


if __name__ == "__main__":
    extract()
