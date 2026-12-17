"""Run both historical engines on the same local recordings without switching branches."""
from pathlib import Path
import hashlib
import shutil
import subprocess
import zipfile

import soundfile as sf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "obj"
ENGINES = {"032": "b109597dfecbc2dbab5ccd997a3e9811106a59b9",
           "040": "26913ecf314dfa5a46934ce129ec1f2ebb672691"}
RAINBOW = "tests/Reyfen.Timbratune.Core.Tests/Fixtures/rainbow"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def recordings():
    objects = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "lfs/objects"
    ref = ENGINES["040"]
    for name in git("ls-tree", "-r", "--name-only", ref, RAINBOW).splitlines():
        digest = git("show", f"{ref}:{name}").split("sha256:")[1].split()[0]
        wav = objects / digest[:2] / digest[2:4] / digest
        if hashlib.sha256(wav.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
        x, fs = sf.read(wav)
        assert fs == 44100 and x.ndim == 1
        yield Path(name).stem, x


def run(label, ref, inputs):
    base = OUT / label
    base.mkdir(parents=True, exist_ok=True)
    git("archive", "--format=zip", "-o", str(base / "src.zip"), ref,
        "Directory.Build.props", "Directory.Packages.props",
        "src/Reyfen.Timbratune.Acoustics", "src/Reyfen.Timbratune.Core")
    with zipfile.ZipFile(base / "src.zip") as archive:
        archive.extractall(base)
    probe = base / "probe"
    probe.mkdir(exist_ok=True)
    shutil.copy(HERE / "Probe.cs", probe)
    (probe / "probe.csproj").write_text("""<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <AssemblyName>Reyfen.Timbratune.Core.Tests</AssemblyName>
  </PropertyGroup>
  <ItemGroup>
    <ProjectReference Include="../src/Reyfen.Timbratune.Core/Reyfen.Timbratune.Core.csproj" />
  </ItemGroup>
</Project>""")
    rows = base / "rows"
    rows.mkdir(exist_ok=True)
    subprocess.run(["dotnet", "run", "-c", "Release", "--", inputs, rows], cwd=probe, check=True)


if __name__ == "__main__":
    inputs = OUT / "inputs"
    inputs.mkdir(parents=True, exist_ok=True)
    for name, x in recordings():
        x.astype("<f8").tofile(inputs / (name + ".pcm"))
    for label, ref in ENGINES.items():
        run(label, ref, inputs)
