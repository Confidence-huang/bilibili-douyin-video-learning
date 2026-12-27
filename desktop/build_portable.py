"""Build an isolated win-amd64 distribution from a clean locked uv environment."""
import argparse
import hashlib
from importlib import metadata
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tomllib
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHARED = ROOT / ".agents/skills/bilibili-video-learning/scripts"
FF_HASH = "5068c88f70c8993661e938b85189dc34eabba225af21ea89cc7421d78c652108"
ENTRY = "app.py browser.py engine.py sites.py providers.py native.py shared.py capture.mjs pyproject.toml"
DEPS = "certifi charset_normalizer Cryptodome idna mutagen requests shiboken6 urllib3 websockets yt_dlp yt_dlp_ejs brotli.py"


def copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", "site-packages", "test", "tests", "idlelib",
            "tkinter", "ensurepip", "turtledemo", "venv", "*.pdb", "*.lib"))
    else:
        shutil.copyfile(src, dest)


def python_runtime(dest):
    base = Path(sys.base_prefix)
    for name in ("python.exe", "pythonw.exe", "python312.dll", "python3.dll",
                 "DLLs", "Lib", "LICENSE.txt", "vcruntime140.dll", "vcruntime140_1.dll"):
        copy(base / name, dest / name)
    (dest / "python312._pth").write_text(
        ".\nDLLs\nLib\nLib/site-packages\n../app\n", encoding="ascii")
    packages = Path(sysconfig.get_path("purelib"))
    out = dest / "Lib/site-packages"
    for name in DEPS.split():
        copy(packages / name, out / name)
    for path in packages.glob("_brotli*.pyd"):
        copy(path, out / path.name)
    qt = packages / "PySide6"
    for pattern in ("*.py", "pyside6.abi3.dll", "*140*.dll", "QtCore.pyd",
                    "QtGui.pyd", "QtWidgets.pyd", "Qt6Core.dll", "Qt6Gui.dll",
                    "Qt6Widgets.dll", "plugins/platforms/qwindows.dll",
                    "plugins/platforms/qoffscreen.dll"):
        files = list(qt.glob(pattern))
        if not files:
            raise FileNotFoundError(pattern)
        for path in files:
            copy(path, out / path.relative_to(packages))
    versions = []
    for dep in metadata.distributions(path=[str(packages)]):
        name = dep.metadata["Name"]
        versions.append(f"{name} {dep.version} https://pypi.org/project/{name}/{dep.version}/")
        for f in dep.files or []:
            if ".dist-info/" in str(f) and ("licens" in str(f).lower() or
                    f.name in ("METADATA", "COPYING", "NOTICE", "entry_points.txt")):
                if ".." in f.parts or f.is_absolute():
                    raise ValueError(f)
                copy(Path(dep.locate_file(f)), out / f)
    return versions


def build(out, ff):
    if sys.version_info[:2] != (3, 12) or sysconfig.get_platform() != "win-amd64":
        raise SystemExit("Use uv-managed CPython 3.12 x64 on Windows")
    if hashlib.sha256(ff.read_bytes()).hexdigest() != FF_HASH:
        raise ValueError("Unexpected FFmpeg archive")
    version = tomllib.loads((HERE / "pyproject.toml").read_text())["project"]["version"]
    bundle = out.resolve() / ("VideoDesk-v" + version.replace("rc", "-rc.") + "-win-x64")
    bundle.mkdir(parents=True, exist_ok=False)
    app = bundle / "app"
    for name in ENTRY.split():
        copy(HERE / name, app / name)
    for name in ("video_core.py", "douyin_ssr.py", "exit_contract.py"):
        copy(SHARED / name, app / "shared_scripts" / name)
    for name in ("LICENSE", "NOTICE"):
        copy(ROOT / name, bundle / name)
    for name in ("LGPL-3.0.txt", "THIRD_PARTY.md", "使用说明.txt"):
        copy(HERE / name, bundle / name)
    versions = python_runtime(bundle / "runtime")
    node = Path(shutil.which("node.exe")).resolve()
    copy(node, app / "bin/node.exe")
    copy(node.parent / "LICENSE", bundle / "node-LICENSE.txt")
    versions += ["CPython " + sys.version.split()[0],
                 "Node.js " + subprocess.check_output([node, "-v"], text=True).strip(),
                 "FFmpeg n8.1.4-49-gaa9f7a5289"]
    (bundle / "components.txt").write_text("\n".join(sorted(versions)) + "\n", encoding="utf-8")
    with ZipFile(ff) as src:
        for item in src.namelist():
            f = Path(item)
            if f.name == "LICENSE.txt":
                (bundle / "ffmpeg-GPL.txt").write_bytes(src.read(item))
            elif f.parent.name == "bin" and (f.suffix == ".dll" or f.name in ("ffmpeg.exe", "ffprobe.exe")):
                (app / "bin" / f.name).write_bytes(src.read(item))
    (bundle / "启动视频下载助手.cmd").write_bytes(
        b'@echo off\r\ncd /d "%~dp0"\r\nstart "" "%~dp0runtime\\pythonw.exe" -B "%~dp0app\\app.py"\r\n')
    subprocess.run([bundle / "runtime/python.exe", "-B", HERE / "smoke_portable.py"],
                   cwd=bundle, check=True)
    archive = bundle.with_name(bundle.name + ".zip")
    with ZipFile(archive, "x", ZIP_DEFLATED, compresslevel=5) as z:
        for f in sorted(bundle.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(bundle.parent))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="ascii")
    print(archive.name, digest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("ffmpeg_archive", type=Path)
    args = parser.parse_args()
    build(args.output, args.ffmpeg_archive)
