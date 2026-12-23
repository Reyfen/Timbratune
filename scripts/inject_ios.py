"""Verify the independently supplied digest before unpacking the engine into an iOS build."""
import hashlib
from pathlib import Path
import plistlib
import re
import sys
import zipfile


def unpack(archive, expected, target):
    if not re.fullmatch('[a-fA-F0-9]{64}',expected) or hashlib.sha256(archive.read_bytes()).hexdigest()!=expected.lower():
        raise ValueError('iOS engine digest mismatch')
    framework='TimbratuneEngine.framework/'
    binary=framework+'TimbratuneEngine'
    info=framework+'Info.plist'
    names={binary,info,'licenses/world.txt','licenses/onnxruntime.txt','licenses/onnxruntime-third-party.txt'}
    with zipfile.ZipFile(archive) as z:
        if set(z.namelist())!=names or len(z.namelist())!=len(names) or any(
                not 0<e.file_size<128*1024*1024 for e in z.infolist()):
            raise ValueError('Unexpected engine contents')
        meta=plistlib.loads(z.read(info))
        if (meta.get('CFBundleIdentifier'),meta.get('CFBundleExecutable'),meta.get('CFBundlePackageType'),
                meta.get('CFBundleSupportedPlatforms'),meta.get('MinimumOSVersion')) != (
                'pl.eleanorakagner.timbratune.engine','TimbratuneEngine','FMWK',['iPhoneOS'],'15.1'):
            raise ValueError('Incorrect framework metadata')
        data=z.read(binary)
        if data[:8]!=bytes.fromhex('cffaedfe0c000001') or data[12:16]!=bytes.fromhex('06000000'):
            raise ValueError('Expected an ARM64 Mach-O dynamic library')
        if not all(name in data for name in (b'_tt_v1_open',b'_tt_v1_analyze',b'_tt_verify_host_executable')):
            raise ValueError('Missing required interface')
        target.mkdir(parents=True,exist_ok=False)
        for name in names:
            dest=target/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(z.read(name))
            dest.chmod(0o755 if name==binary else 0o644)


if __name__=='__main__':
    unpack(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
