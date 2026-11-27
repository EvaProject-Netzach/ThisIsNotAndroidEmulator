"""Unit tests for core.paths resource resolution."""

from __future__ import annotations

import sys
from pathlib import Path

from tinae.core import paths


def test_resource_path_dev_mode(monkeypatch) -> None:
    """In dev mode, resource_path resolves relative to the repository root."""
    monkeypatch.delattr(sys, "_MEIPASS", raising=False)
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    resolved = paths.resource_path("locales/en.json")
    assert resolved.is_file()
    assert resolved.name == "en.json"


def test_resource_path_frozen_mode(monkeypatch, tmp_path: Path) -> None:
    """In PyInstaller frozen mode, resource_path resolves inside sys._MEIPASS."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    resolved = paths.resource_path("locales/es.json")
    assert resolved == tmp_path / "locales" / "es.json"
