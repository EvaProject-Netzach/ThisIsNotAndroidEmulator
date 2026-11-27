"""Resource and runtime path resolution for local dev and PyInstaller bundles."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "TINAE"


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller or Nuitka frozen executable."""
    return bool(
        (getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))
        or "__compiled__" in globals()
    )


def get_bundle_root() -> Path:
    """Return the root directory containing bundled read-only resources.

    Supports PyInstaller (``sys._MEIPASS``), Nuitka onefile extraction root,
    and local development (repository root).
    """
    if hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS"))
    resolved = Path(__file__).resolve()
    for idx in (2, 3):
        if len(resolved.parents) > idx:
            candidate = resolved.parents[idx]
            if (candidate / "locales").is_dir():
                return candidate
    return resolved.parents[3]


def resource_path(relative_path: str | Path) -> Path:
    """Resolve a read-only resource path for both dev and packaged runs.

    Args:
        relative_path: Path relative to the project/bundle root
            (e.g. ``locales/en.json`` or ``assets/flags/es.png``).

    Returns:
        Resolved absolute ``Path``.
    """
    return get_bundle_root() / Path(relative_path)


def get_app_data_dir() -> Path:
    """Return the writable application data directory for logs and downloads."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data)
    else:
        base = Path.home() / ".local" / "share"
    app_dir = base / APP_DIR_NAME
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def get_logs_dir() -> Path:
    """Return (and ensure) the directory where session log files are stored."""
    logs_dir = get_app_data_dir() / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    return logs_dir


def get_downloads_dir() -> Path:
    """Return (and ensure) the directory for downloaded archives and APKs."""
    downloads_dir = get_app_data_dir() / "downloads"
    downloads_dir.mkdir(parents=True, exist_ok=True)
    return downloads_dir


def get_tools_dir() -> Path:
    """Return (and ensure) the directory for on-demand helper tools (e.g. ADB)."""
    tools_dir = get_app_data_dir() / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)
    return tools_dir
