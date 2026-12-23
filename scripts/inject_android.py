"""Validate the exact private artifact before MSBuild or signing can see it."""
import hashlib
from io import BytesIO
from pathlib import Path
import re
import sys
import zipfile


def inject(archive, digest, target):
    package = Path(archive).read_bytes()
    if not re.fullmatch(r"[a-fA-F0-9]{64}", digest) or hashlib.sha256(package).hexdigest() != digest.lower():
        raise ValueError("Wrong Android package digest")
    files = {"arm64-v8a/" + lib for lib in ("libTimbratuneEngine.so", "libtt23.so", "libonnxruntime.so")}
    files.update("licenses/" + f for f in ("world.txt", "onnxruntime.txt", "onnxruntime-third-party.txt"))
    with zipfile.ZipFile(BytesIO(package)) as z:
        if sorted(z.namelist()) != sorted(files):
            raise ValueError("Unexpected or duplicate Android entry")
        validated = {}
        for info in z.infolist():
            if not 0 < info.file_size < 100 * 1024**2:
                raise ValueError("Invalid Android entry size")
            data = z.read(info)
            if info.filename.endswith(".so"):
                if not data.startswith(b"\x7fELF\x02\x01") or data[16:20] != b"\x03\x00\xb7\x00":
                    raise ValueError("Expected an ARM64 shared object")
                if b"tt_measure_asset_us" in data:
                    raise ValueError("Benchmark build denied")
            else:
                data.decode("utf-8-sig")
            validated[info.filename] = data
    base = Path(target)
    base.mkdir(parents=True, exist_ok=False)
    for name, data in validated.items():
        dest = base / name
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes(data)


if __name__ == "__main__":
    inject(*sys.argv[1:])
