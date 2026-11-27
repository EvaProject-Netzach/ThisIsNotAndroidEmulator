"""Build helper for packaging TINAE into a single portable Windows executable."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Invoke PyInstaller with ``tinae.spec``."""
    project_root = Path(__file__).resolve().parent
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
