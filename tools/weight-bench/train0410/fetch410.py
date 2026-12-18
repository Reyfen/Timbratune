"""Fetch only the 12 example clips linked from Berkeley's public DSFD page."""
from pathlib import Path
import re
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor

URL = 'https://berkeley-speech-group.github.io/DisentangledSourceFilterDataset/'
DEST = Path(__file__).resolve().parents[1]/'obj/weight0410/dsfd'


def get(path):
    dest = DEST/Path(path).parent.name/Path(path).name
    if not dest.exists():
        dest.parent.mkdir(parents=True,exist_ok=True)
        with urlopen(URL+path,timeout=40) as response:
            data = response.read(12_000_000)
        assert data[:4]==b'RIFF' and data[8:12]==b'WAVE'
        dest.with_suffix('.partial').write_bytes(data)
        dest.with_suffix('.partial').replace(dest)
    return dest.stat().st_size


if __name__=='__main__':
    with urlopen(URL,timeout=40) as response:
        page = response.read().decode()
    files = sorted(set(re.findall(
        r'src="\./(resources/audios/dsfd/(?:high-high-low|low-low-high|low-low-low|med-med-low)/(?:aa|sent_1|sent_2)\.wav)"',page)))
    assert len(files)==12
    with ThreadPoolExecutor(4) as pool:
        print(len(files),'examples',sum(pool.map(get,files)),'bytes')
