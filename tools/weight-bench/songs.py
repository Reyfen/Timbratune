"""CCMusic SDVED, using the mapping published with SDVED-TDA. Audio stays local."""
import io
from pathlib import Path
import numpy as np
import pandas as pd
import soundfile as sf
from acoustic import OUT, resample
from external import probe

# Explicit IDs, not alphabetical order. See NYCU APSIPA_2026, evaluation notes.
PERFORMERS = "DH DZW DL GY HYW HY KYX LJQ LX LZQ LYR LYH OYYX SCX TGL WHL WZB WYW YFC YHD YHA YYH".split()
SONGS = "但愿人长久 我只在乎你 甜蜜蜜 如果没有你 至少还有你 月亮代表我的心".split()


def labels():
    df = pd.read_json(OUT/"thick.json")
    df["singer"] = df.audioFile.map(lambda v: PERFORMERS.index(Path(v).parent.name))
    df["song"] = df.audioFile.map(lambda v: 1+SONGS.index(Path(v).stem.split("_")[1]))
    assert len(df.groupby(["singer","song"]))==len(df)==132
    df["rec_id"]=[f"sd{i}_{j}" for i,j in zip(df.singer,df.song)]
    return df


def clips(song):
    import pyarrow.parquet as pq
    seen=set()
    f=pq.ParquetFile(OUT/f"song{song}.parquet")
    for batch in f.iter_batches(batch_size=1, columns=["audio","singer_id"]):
        row=batch.to_pylist()[0]
        singer=row["singer_id"]
        key=f"sd{singer}_{song}"
        assert singer not in seen and 0<=singer<22
        seen.add(singer)
        x,fs=sf.read(io.BytesIO(row["audio"]["bytes"]),always_2d=True)
        yield dict(rec_id=key),resample(x.mean(axis=1),fs,44100)
    assert len(seen)==22


def corpus(version="032"):
    return pd.concat(pd.read_csv(OUT/f"sd_{i}_{version}.csv") for i in range(1,7))


if __name__=="__main__":
    import sys
    for v in sys.argv[1:] or ["032"]:
        for i in range(1,7):
            probe(f"sd_{i}_{v}",clips(i),v)
        assert set(labels().rec_id)==set(corpus(v).rec_id)
