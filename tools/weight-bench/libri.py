"""Download only public LibriTTS-R utterances rated by human listeners in LibriTTS-VI."""
import csv
import io
from pathlib import Path
import time
from urllib.parse import urlparse

import requests
import pyarrow.parquet as pq
import soundfile as sf
from run import OUT

DATASET = "mythicinfinity/libritts_r"
LABELS = "https://raw.githubusercontent.com/sony/LibriTTS-VI/main/LibriTTS-VI_labeled_130.tsv"


def get(url, params=None):
    for delay in (5, 15, 60, 120, 120):
        r = requests.get(url, params=params, timeout=90)
        if r.status_code not in (429, 502, 503, 504):
            break
        time.sleep(max(delay, int(r.headers.get("Retry-After", 0))))
    if not r.ok:
        raise RuntimeError(f"Data request failed: HTTP {r.status_code}")
    return r


def main():
    folder = OUT/"libri"
    folder.mkdir(exist_ok=True)
    tsv = OUT/"vi.tsv"
    if not tsv.exists():
        tsv.write_bytes(get(LABELS).content)
    groups = {}
    with tsv.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for r in rows:
        path = Path(r["wav_path"])
        if not (folder/path.name).exists():
            groups.setdefault(path.parts[1].replace("-", "."), []).append(path.stem)
    for split, ids in groups.items():
        path = OUT/(split+".parquet")
        if not path.exists():
            file = f"{split.split('.')[1]}/{split}-00000-of-00001.parquet"
            path.write_bytes(get("https://huggingface.co/datasets/ylacombe/libritts_r_tags/resolve/main/"+file).content)
        index = pq.read_table(path, columns=["id"]).column(0).to_pylist()
        positions = {key: i for i,key in enumerate(index)}
        print(split, len(index), len(ids), "left", flush=True)

        for key in ids:
            time.sleep(1.0)
            row = get("https://datasets-server.huggingface.co/rows",
                      dict(dataset=DATASET, config="all", split=split, offset=positions[key],
                           length=1)).json()["rows"][0]["row"]
            if row["id"] != key:
                raise ValueError(f"Different index for {key}")
            url = row["audio"][0]["src"]
            assert urlparse(url).hostname == "datasets-server.huggingface.co"
            x, fs = sf.read(io.BytesIO(get(url).content))
            sf.write(folder/(key+".wav"), x, fs)



if __name__ == "__main__":
    main()
