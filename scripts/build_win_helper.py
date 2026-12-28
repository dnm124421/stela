"""Compile helpers/win/stela_uia.cs using Windows' built-in .NET Framework 4.x csc.exe."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "helpers" / "win" / "stela_uia.cs"
OUT_DIR = ROOT / "helpers" / "bin"
OUT_EXE = OUT_DIR / "stela-uia.exe"
STAMP_FILE = OUT_DIR / ".stela-uia.sha256"


def find_csc() -> Path:
    sys_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    candidates = [
        sys_root / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe",
        sys_root / "Microsoft.NET" / "Framework" / "v4.0.30319" / "csc.exe",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise FileNotFoundError("Could not locate .NET Framework csc.exe")


def build(force: bool = False) -> Path:
    if sys.platform != "win32":
        raise RuntimeError("stela-uia.exe can only be built on Windows")
    if not SOURCE.exists():
        raise FileNotFoundError(f"Missing C# source: {SOURCE}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(SOURCE.read_bytes() + Path(__file__).read_bytes()).hexdigest()
    if not force and OUT_EXE.exists() and STAMP_FILE.exists():
        if STAMP_FILE.read_text(encoding="utf-8").strip() == digest:
            return OUT_EXE

    csc = find_csc()
    fx_dir = csc.parent
    wpf_dir = fx_dir / "WPF"
    args = [
        str(csc),
        "/nologo",
        "/target:exe",
        "/platform:anycpu",
        "/optimize+",
        "/warnaserror+",
        "/utf8output",
        f"/out:{OUT_EXE}",
        f"/reference:{wpf_dir / 'WindowsBase.dll'}",
        f"/reference:{wpf_dir / 'UIAutomationTypes.dll'}",
        f"/reference:{wpf_dir / 'UIAutomationClient.dll'}",
        f"/reference:{fx_dir / 'System.Web.Extensions.dll'}",
        str(SOURCE),
    ]
    res = subprocess.run(args, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"csc.exe failed ({res.returncode}):\n{res.stdout}\n{res.stderr}")

    STAMP_FILE.write_text(digest, encoding="utf-8")
    return OUT_EXE


if __name__ == "__main__":
    exe = build(force="--force" in sys.argv[1:])
    print(f"Built {exe}")
