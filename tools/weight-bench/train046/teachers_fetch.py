"""Cache the 42 linked examples on Berkeley's public research page, without playback."""
from pathlib import Path
import re
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor

URL = 'https://berkeley-speech-group.github.io/VersatileVoiceDataset/'
DIR = Path(__file__).resolve().parents[1]/'obj/weight046/vvd'


def fetch(path):
    dest = DIR/path.rsplit('/',3)[1]/Path(path).parent.name/Path(path).name
    if not dest.exists():
        dest.parent.mkdir(parents=True,exist_ok=True)
        with urlopen(URL+path,timeout=45) as reply:
            audio = reply.read(15_000_000)
        assert audio.startswith(b'RIFF') and audio[8:12]==b'WAVE'
        dest.with_suffix('.partial').write_bytes(audio)
        dest.with_suffix('.partial').replace(dest)
    return dest.stat().st_size


if __name__=='__main__':
    with urlopen(URL,timeout=45) as reply:
        html = reply.read().decode()
    files = sorted(set(re.findall(
        r'src="\./(resources/audios/vvd_files/00[123]/(?:high|med|low)-(?:high|med|low)-(?:high|med|low)/(?:key|hit)\.wav)"',html)))
    assert len(files)==42
    with ThreadPoolExecutor(4) as pool:
        print(len(files),'examples',sum(pool.map(fetch,files)),'bytes')
