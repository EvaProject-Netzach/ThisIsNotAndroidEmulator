"""Unit tests for core.extractor (.zip and .7z extraction)."""

from __future__ import annotations

import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tinae.core.extractor import (
    ExtractionError,
    ensure_7zr_executable,
    extract_archive,
    extract_zip,
)
from tinae.core.logger import DualLogger
from tinae.core.models import LogLevel, LogRecord
from tinae.core.runner import CommandResult


def test_extract_zip_extracts_files_and_logs_lines(tmp_path: Path) -> None:
    """extract_zip unpacks files safely and streams entries to DualLogger."""
    zip_path = tmp_path / "tools.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("platform-tools/adb.exe", b"stub-adb")

    logger = DualLogger(log_file=tmp_path / "extract_zip.log")
    records: list[LogRecord] = []
    logger.subscribe(records.append)

    out_dir = extract_archive(zip_path, tmp_path / "out", logger)
    logger.close()

    assert (out_dir / "platform-tools" / "adb.exe").read_bytes() == b"stub-adb"
    assert any(
        r.level == LogLevel.OUTPUT and "platform-tools/adb.exe" in r.message
        for r in records
    )


def test_extract_zip_blocks_path_traversal(tmp_path: Path) -> None:
    """extract_zip rejects archives containing parent-directory traversal."""
    zip_path = tmp_path / "evil.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("../escape.txt", b"nope")

    logger = DualLogger(log_file=tmp_path / "extract_evil.log")
    with pytest.raises(ExtractionError):
        extract_zip(zip_path, tmp_path / "safe_out", logger)
    logger.close()


def test_extract_7z_invokes_command_runner(tmp_path: Path) -> None:
    """extract_archive dispatches .7z files to 7zr.exe via CommandRunner."""
    archive = tmp_path / "wsa.7z"
    archive.write_bytes(b"7z-stub")
    fake_7zr = tmp_path / "7zr.exe"
    fake_7zr.write_bytes(b"exe-stub")

    mock_runner = MagicMock()
    mock_runner.run.return_value = CommandResult(
        command=[str(fake_7zr)], returncode=0, stdout="Everything is Ok", stderr=""
    )

    logger = DualLogger(log_file=tmp_path / "extract_7z.log")
    out_dir = extract_archive(
        archive,
        tmp_path / "wsa_out",
        logger,
        runner=mock_runner,
        seven_zip_path=fake_7zr,
    )
    logger.close()

    assert out_dir == tmp_path / "wsa_out"
    called_cmd = mock_runner.run.call_args.args[0]
    assert called_cmd[0] == str(fake_7zr)
    assert "x" in called_cmd
    assert str(archive) in called_cmd


def test_ensure_7zr_executable_downloads_on_demand_when_missing(
    monkeypatch, tmp_path: Path
) -> None:
    """ensure_7zr_executable downloads 7zr.exe to tools_dir when not bundled."""
    monkeypatch.setattr("tinae.core.extractor.shutil.which", lambda _name: None)
    monkeypatch.setattr(
        "tinae.core.extractor.resource_path", lambda _rel: tmp_path / "missing"
    )

    tools_dir = tmp_path / "tools"
    resp = MagicMock()
    resp.headers = {"Content-Length": "6"}
    resp.iter_content.return_value = iter([b"7zrbin"])
    resp.__enter__ = MagicMock(return_value=resp)
    resp.__exit__ = MagicMock(return_value=False)
    session = MagicMock()
    session.get.return_value = resp

    logger = DualLogger(log_file=tmp_path / "dl_7zr.log")
    exe = ensure_7zr_executable(logger, tools_dir=tools_dir, session=session)
    logger.close()

    assert exe == tools_dir / "7zr.exe"
    assert exe.read_bytes() == b"7zrbin"
