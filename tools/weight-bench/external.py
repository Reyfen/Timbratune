"""Prepare locked tests. No redistribution of source audio or individual ratings."""
import io
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
from xml.etree import ElementTree as ET
import zipfile

import numpy as np
import pandas as pd
import pyworld
import soundfile as sf

from acoustic import DATA, OUT, FS, inventory, reading, singing, features, resample
from contrast import contrast


def verified_tokens(z):
    # The workbook uses a circle to mark the requested quality. Discard
    # ambiguous and alternate productions instead of using folder names alone.
    with zipfile.ZipFile(io.BytesIO(z.read("TPUVQ_v1/VQ_IntendedVsProduced.xlsx"))) as book:
        strings = ["".join(t.itertext()) for t in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        for sheet, quality in [(1, "ModalV"), (7, "BreathyV"), (8, "TenseV")]:
            xml = ET.fromstring(book.read(f"xl/worksheets/sheet{sheet}.xml"))
            cells = {}
            for c in xml.findall(".//{*}c"):
                if c.get("t") == "s":
                    cells[c.get("r")] = strings[int(c.findtext("{*}v"))]
            assert cells["B1"].replace(" ", "").startswith(quality)
            for i in range(5, 21):
                speaker = cells[f"A{i}"]
                for col in "BCDEFGHIJKLMNOPQRSTUVW":
                    if cells.get(f"{col}{i}") != "\u3007":
                        continue
                    task = cells[col+"4"]
                    level = "_soft" if col < "I" else "_loud" if "P" <= col <= "V" else ""
                    stem = task + level
                    path = f"TPUVQ_v1/{quality}/{speaker}/{stem}.wav"
                    yield path, dict(rec_id=f"{speaker}_{stem}_{quality}", speaker=speaker,
                                     task=task, level=level or "_normal", quality=quality)


def toyama():
    with zipfile.ZipFile(OUT/"TPUVQ_v1.zip") as z:
        for path, info in verified_tokens(z):
            x, fs = sf.read(io.BytesIO(z.read(path)))
            assert fs == 44100
            yield info, x


def shifted(meta):
    regular = reading(meta).query("text_id == 'rainbow_01' and style == 'regular'")
    for r in regular.itertuples():
        x, fs = sf.read(DATA/r.audio_path)
        x = resample(x, fs)[:FS*5].astype(np.float64)
        f0, t = pyworld.dio(x, FS, f0_floor=70, f0_ceil=500)
        f0 = pyworld.stonemask(x, f0, t, FS)
        spec = pyworld.cheaptrick(x, f0, t, FS, f0_floor=70)
        noise = pyworld.d4c(x, f0, t, FS, fft_size=2*(spec.shape[1]-1))
        for shift in (-5, 0, 5):
            y = pyworld.synthesize(f0*2**(shift/12), spec, noise, FS)
            yield dict(rec_id=f"{r.speaker_uid}_{shift}", speaker=r.speaker_uid,
                       shift=shift), resample(y, FS, 44100)


def fourth(meta):
    for r in singing(meta).query("speaker_uid == 'vmd_s4'").itertuples():
        yield dict(rec_id=r.rec_id), sf.read(DATA/r.audio_path)[0]


def probe(name, gen, version="032"):
    dest = OUT / (name+".csv")
    if dest.exists():
        return
    probe_dir = OUT/version/"probe"
    runner = probe_dir/"bin/Release/net10.0/Reyfen.Timbratune.Core.Tests.dll"
    records = []
    with TemporaryDirectory(dir=OUT) as tmp:
        folder = Path(tmp)
        for info, x in gen:
            if name != "fourth":
                info.update(features(x, 44100), original=contrast(x))
            x.astype("<f8").tofile(folder / (info["rec_id"]+".pcm"))
            records.append(info)
        print(name, len(records), "running", version, flush=True)
        subprocess.run(["dotnet", runner, tmp, tmp], cwd=probe_dir, check=True)
        for info in records:
            df = pd.read_csv(folder / (info["rec_id"]+".csv"))
            info["legacy"] = df.legacy.mean()
            info["app_hz"] = df.f0.median()
            if name == "manual_extra":
                for col in ["f1", "f2", "f3", "b1", "b2", "b3"]:
                    info["app_"+col] = df[col].median()
                info["raw"] = (df.h1-df.a3).median()
                info["pitch_span"] = np.log2(df.f0.quantile(.90)/df.f0.quantile(.10))
                info["contrast_span"] = df.legacy.quantile(.90)-df.legacy.quantile(.10)
    pd.DataFrame(records).to_csv(dest, index=False)


if __name__ == "__main__":
    meta = inventory()
    probe("shifted", shifted(meta))
    probe("toyama", toyama())
    probe("fourth", fourth(meta))
