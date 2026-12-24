"""Verify the independently supplied digest before unpacking the engine into an iOS build."""
import hashlib
from pathlib import Path
import plistlib
import re
import sys
import zipfile


def internal_version(meta, marketing):
    # The framework revision is assigned by the engine build. The Apple upload
    # counter belongs to the app and must never be used as the engine revision.
    if not re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+', marketing) or meta.get('CFBundleShortVersionString') != marketing:
        raise ValueError('Framework does not match the app release')
    revision = meta.get('CFBundleVersion')
    if not isinstance(revision, str) or not re.fullmatch(r'[1-9][0-9]{0,4}', revision) or int(revision) > 65534:
        raise ValueError('Expected a positive engine build revision')
    return f'{marketing}.{revision}'


def unpack(archive, expected, target, marketing=None):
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
        version = internal_version(meta, marketing) if marketing is not None else None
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
        return version


if __name__=='__main__':
    if len(sys.argv) not in (4, 5):
        raise SystemExit('Expected ARCHIVE SHA256 DIRECTORY [MARKETING_VERSION]')
    version = unpack(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), *sys.argv[4:])
    if version is not None:
        print(version)
