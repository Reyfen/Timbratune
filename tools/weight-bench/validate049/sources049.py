"""Download pinned text annotations only. Keep the upstream data outside the repository."""
import requests
from freeze import DEST,digest

BASE = 'https://raw.githubusercontent.com/vTAD2025-Challenge/vTAD/b4ab83d51d1243e4b420b06a266ea2726fbd52a2/Dataset/attribute_pair/'
DREAM = 'https://huggingface.co/datasets/Higobeatz/DreamVoiceDB/resolve/ca05f776d06fe9bba59eb3d2252be2515e18cdae/dreamvoice_s1_raw_label.csv'
FILES = {
    'seen.txt':'bd6c4cdba6f1e1adbec13beccd3363dacb4205fae17f01732db9fbddb458a9af',
    'train.txt':'5ebfce6d6f9fda59be6bb8fa15397eb7f57fcfed1d46e340f9bdad36c150f31a',
    'unseen.txt':'ca316de896fdf03ea655ec16804c615f4230047ca93ad941877a5da023705746',
    'dreamvoice.csv':'cd625cacae1e27d573d9b72d0e5e2e04fbef79d9512af52f4f795eba756e4f3d'
}


def labels(download=False):
    for key,sha in FILES.items():
        dest = DEST/key
        if not dest.exists() and download:
            DEST.mkdir(exist_ok=True,parents=True)
            data = requests.get(DREAM if key.endswith('.csv') else BASE+key,timeout=60)
            data.raise_for_status()
            dest.write_bytes(data.content)
        if digest(dest)!=sha:
            raise RuntimeError(f'Unexpected annotation data for {key}')


if __name__=='__main__':
    labels(download=True)
