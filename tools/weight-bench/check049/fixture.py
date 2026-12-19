"""Join the four speech fixtures used by the desktop recording check."""
from pathlib import Path
import wave

bench = Path(__file__).resolve().parents[1]
src = bench.parents[1] / 'tests' / 'Reyfen.Timbratune.Core.Tests' / 'Fixtures'
target = bench / 'obj' / 'main049' / 'check.wav'
target.parent.mkdir(parents=True, exist_ok=True)
with wave.open(str(target), 'wb') as out:
    out.setparams((1, 2, 44100, 0, 'NONE', ''))
    for clip in ['f294', 'm311', 'f339', 'm345']:
        with wave.open(str(src / f'vctk_{clip}.wav'), 'rb') as f:
            assert f.getframerate() == 44100 and f.getsampwidth() == 2 and f.getnchannels() == 1
            out.writeframes(f.readframes(f.getnframes()))
