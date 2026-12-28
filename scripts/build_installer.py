"""Build STELA standalone Windows bundle (PyInstaller + StelaShell.exe) and dark C# STELA-Setup-v<version>.exe."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist"
STAGE_DIR = DIST_DIR / "stela"
BUILD_DIR = ROOT / "build"
RELEASE_DIR = ROOT / "release"
SETUP_CS = ROOT / "packaging" / "StelaSetup.cs"
ICON_PATH = ROOT / "assets" / "stela.ico"


def main() -> int:
    sys.path.insert(0, str(ROOT))
    from stela import __version__
    from scripts.build_win_helper import build as build_uia, find_csc
    from scripts.build_shell import build_shell

    uia_exe = build_uia()
    shell_exe = build_shell()
    print(f"Verified helpers: {uia_exe.name}, {shell_exe.name}")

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
        f"{ROOT / 'stela' / 'ui'};stela/ui",
        "--add-data",
        f"{uia_exe};helpers/bin",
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
    if ICON_PATH.exists():
        cmd.extend(["--icon", str(ICON_PATH)])

    print("Running PyInstaller...")
    subprocess.run(cmd, cwd=ROOT, check=True)

    # Place StelaShell.exe and WebView2 runtime DLLs alongside stela.exe
    bin_dir = ROOT / "helpers" / "bin"
    for name in (
        "StelaShell.exe",
        "Microsoft.Web.WebView2.Core.dll",
        "Microsoft.Web.WebView2.WinForms.dll",
        "WebView2Loader.dll",
    ):
        shutil.copy2(bin_dir / name, STAGE_DIR / name)

    # Compile self-contained Uninstall.exe into staging directory
    csc = find_csc()
    common_refs = [
        "/r:System.IO.Compression.dll",
        "/r:System.IO.Compression.FileSystem.dll",
        "/r:System.Windows.Forms.dll",
        "/r:System.Drawing.dll",
        "/r:System.Core.dll",
    ]
    uninst_exe = STAGE_DIR / "Uninstall.exe"
    uninst_cmd = [
        str(csc),
        "/nologo",
        "/target:winexe",
        "/platform:x64",
        "/optimize+",
        *common_refs,
        f"/out:{uninst_exe}",
    ]
    if ICON_PATH.exists():
        uninst_cmd.append(f"/win32icon:{ICON_PATH}")
    uninst_cmd.append(str(SETUP_CS))
    subprocess.run(uninst_cmd, cwd=ROOT, check=True)

    # Pack payload.zip
    payload_zip = BUILD_DIR / "payload.zip"
    payload_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(payload_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(STAGE_DIR.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(STAGE_DIR).as_posix())

    # Compile single-file STELA-Setup-v<version>.exe embedding payload.zip
    setup_exe = RELEASE_DIR / f"STELA-Setup-v{__version__}.exe"
    setup_cmd = [
        str(csc),
        "/nologo",
        "/target:winexe",
        "/platform:x64",
        "/optimize+",
        *common_refs,
        f"/resource:{payload_zip},payload.zip",
        f"/out:{setup_exe}",
    ]
    if ICON_PATH.exists():
        setup_cmd.append(f"/win32icon:{ICON_PATH}")
    setup_cmd.append(str(SETUP_CS))
    subprocess.run(setup_cmd, cwd=ROOT, check=True)

    sha256 = hashlib.sha256(setup_exe.read_bytes()).hexdigest()
    checksum_file = RELEASE_DIR / f"STELA-Setup-v{__version__}.exe.sha256"
    checksum_file.write_text(f"{sha256}  {setup_exe.name}\n", encoding="utf-8")
    print(f"Built dark C# installer: {setup_exe} ({setup_exe.stat().st_size} bytes)")
    print(f"SHA-256: {sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
