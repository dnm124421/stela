"""Compile helpers/win/StelaShell.cs into helpers/bin/StelaShell.exe and copy WebView2 runtime DLLs."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.build_win_helper import find_csc  # noqa: E402

SOURCE = ROOT / "helpers" / "win" / "StelaShell.cs"
OUT_DIR = ROOT / "helpers" / "bin"
OUT_EXE = OUT_DIR / "StelaShell.exe"
STAMP_FILE = OUT_DIR / ".StelaShell.sha256"
WV2_DIR = ROOT / "vendor" / "webview2"
ICON_PATH = ROOT / "assets" / "stela.ico"


def build_shell(force: bool = False) -> Path:
    if sys.platform != "win32":
        raise RuntimeError("StelaShell.exe can only be built on Windows")
    if not WV2_DIR.exists():
        raise FileNotFoundError(f"Missing WebView2 binaries in {WV2_DIR}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for dll in ("Microsoft.Web.WebView2.Core.dll", "Microsoft.Web.WebView2.WinForms.dll", "WebView2Loader.dll"):
        src = WV2_DIR / dll
        if not src.exists():
            raise FileNotFoundError(f"Missing WebView2 file: {src}")
        dst = OUT_DIR / dll
        if not dst.exists() or dst.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dst)

    h = hashlib.sha256(SOURCE.read_bytes() + Path(__file__).read_bytes())
    if ICON_PATH.exists():
        h.update(ICON_PATH.read_bytes())
    digest = h.hexdigest()

    if not force and OUT_EXE.exists() and STAMP_FILE.exists():
        if STAMP_FILE.read_text(encoding="utf-8").strip() == digest:
            return OUT_EXE

    csc = find_csc()
    fx_dir = csc.parent
    args = [
        str(csc),
        "/nologo",
        "/target:winexe",
        "/platform:x64",
        "/optimize+",
        "/utf8output",
        f"/out:{OUT_EXE}",
        f"/reference:{OUT_DIR / 'Microsoft.Web.WebView2.Core.dll'}",
        f"/reference:{OUT_DIR / 'Microsoft.Web.WebView2.WinForms.dll'}",
        f"/reference:{fx_dir / 'System.Web.Extensions.dll'}",
        "/reference:System.Windows.Forms.dll",
        "/reference:System.Drawing.dll",
        str(SOURCE),
    ]
    if ICON_PATH.exists():
        args.insert(-1, f"/win32icon:{ICON_PATH}")

    res = subprocess.run(args, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"csc.exe failed ({res.returncode}):\n{res.stdout}\n{res.stderr}")
    STAMP_FILE.write_text(digest, encoding="utf-8")
    return OUT_EXE


if __name__ == "__main__":
    exe = build_shell(force="--force" in sys.argv[1:])
    print(f"Built {exe}")
