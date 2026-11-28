"""Build helper for packaging TINAE into a portable Windows executable via Nuitka."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Invoke Nuitka (--onefile) to build ``dist/TINAE.exe``."""
    project_root = Path(__file__).resolve().parent
    dist_dir = project_root / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    src_path = str(project_root / "src")
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{src_path}{os.pathsep}{existing_pp}" if existing_pp else src_path

    cmd = [
        sys.executable,
        "-m",
        "nuitka",
        "--onefile",
        "--remove-output",
        "--assume-yes-for-downloads",
        "--enable-plugin=tk-inter",
        "--windows-console-mode=disable",
        "--windows-uac-admin",
        f"--windows-icon-from-ico={project_root / 'assets' / 'icons' / 'tinae.ico'}",
        f"--include-data-dir={project_root / 'locales'}=locales",
        f"--include-data-dir={project_root / 'assets'}=assets",
        "--include-package-data=customtkinter",
        "--company-name=TINAE Open Source",
        "--product-name=TINAE - This Is Not Android Emulator",
        "--file-description=Windows Subsystem for Android Installer",
        "--file-version=1.0.0.0",
        "--product-version=1.0.0.0",
        f"--output-dir={dist_dir}",
        "--output-filename=TINAE.exe",
        str(project_root / "src" / "tinae" / "main.py"),
    ]
    print("Running:", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(project_root), env=env)


if __name__ == "__main__":
    raise SystemExit(main())
