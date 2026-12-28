"""Build STELA standalone Windows bundle (PyInstaller) and Inno Setup installer."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build"
RELEASE_DIR = ROOT / "release"
ISS_FILE = ROOT / "packaging" / "stela.iss"


def find_iscc() -> Path:
    candidates = [
        shutil.which("ISCC.exe"),
        shutil.which("iscc"),
        r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        r"C:\Program Files\Inno Setup 6\ISCC.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return Path(c)
    raise FileNotFoundError("Inno Setup 6 (ISCC.exe) not found. Install JRSoftware.InnoSetup.")


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from stela import __version__
    from scripts.build_win_helper import build as build_helper

    helper_exe = build_helper()
    print(f"Verified UIA helper: {helper_exe}")

    for folder in (DIST_DIR, BUILD_DIR):
        if folder.exists():
            shutil.rmtree(folder)
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    pyinstaller_exe = shutil.which("pyinstaller")
    if not pyinstaller_exe:
        candidate = Path(sys.executable).parent / "pyinstaller.exe"
        if candidate.exists():
            pyinstaller_exe = str(candidate)
    if not pyinstaller_exe:
        raise FileNotFoundError("pyinstaller not found in current Python environment.")

    cmd = [
        pyinstaller_exe,
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        "stela",
        "--paths",
        str(ROOT),
        "--add-data",
        f"{ROOT / 'config'};config",
        "--add-data",
        f"{helper_exe};helpers/bin",
        "--add-data",
        f"{ROOT / 'README.md'};.",
        "--add-data",
        f"{ROOT / 'THIRD_PARTY_LICENSES.md'};.",
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops.auto",
        "--hidden-import",
        "uvicorn.protocols.http.auto",
        "--hidden-import",
        "uvicorn.lifespan.on",
        "--collect-submodules",
        "stela",
        str(ROOT / "stela" / "main.py"),
    ]
    print("Running PyInstaller...")
    subprocess.run(cmd, cwd=ROOT, check=True)

    iscc = find_iscc()
    print(f"Running Inno Setup compiler: {iscc}")
    subprocess.run([str(iscc), str(ISS_FILE)], cwd=ROOT, check=True)

    setup_exe = RELEASE_DIR / f"STELA-Setup-v{__version__}.exe"
    if not setup_exe.exists():
        raise FileNotFoundError(f"Expected installer not found: {setup_exe}")

    sha256 = hashlib.sha256(setup_exe.read_bytes()).hexdigest()
    checksum_file = RELEASE_DIR / f"STELA-Setup-v{__version__}.exe.sha256"
    checksum_file.write_text(f"{sha256}  {setup_exe.name}\n", encoding="utf-8")
    print(f"Built installer: {setup_exe} ({setup_exe.stat().st_size} bytes)")
    print(f"SHA-256: {sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
