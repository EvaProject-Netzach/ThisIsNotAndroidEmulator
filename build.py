"""Build helper for packaging TINAE into a single portable Windows executable."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import requests

SEVEN_ZIP_URL = "https://www.7-zip.org/a/7zr.exe"


def ensure_build_7zr(project_root: Path) -> Path:
    """Download ``7zr.exe`` into ``build/7zr.exe`` for bundling if missing."""
    dest = project_root / "build" / "7zr.exe"
    if dest.is_file():
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading 7zr.exe from {SEVEN_ZIP_URL}...")
    with requests.get(SEVEN_ZIP_URL, stream=True, timeout=30.0) as resp:
        resp.raise_for_status()
        with open(dest, "wb") as handle:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    handle.write(chunk)
    return dest


def main() -> int:
    """Download 7zr.exe and invoke PyInstaller with ``tinae.spec``."""
    project_root = Path(__file__).resolve().parent
    ensure_build_7zr(project_root)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        str(project_root / "tinae.spec"),
    ]
    print("Running:", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(project_root))


if __name__ == "__main__":
    raise SystemExit(main())
