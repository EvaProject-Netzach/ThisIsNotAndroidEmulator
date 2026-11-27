"""Unit tests for core.adb_manager Platform Tools, WSA connect, and APK install."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tinae.core.adb_manager import (
    AdbError,
    connect_wsa,
    ensure_platform_tools,
    ensure_wsa_running,
    install_apk,
)
from tinae.core.logger import DualLogger
from tinae.core.runner import CommandResult


def _build_platform_tools_zip_bytes() -> bytes:
    """Create an in-memory zip containing platform-tools/adb.exe."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("platform-tools/adb.exe", b"fake-adb-binary")
    return buf.getvalue()


def test_ensure_platform_tools_downloads_once_and_reuses(tmp_path: Path) -> None:
    """ensure_platform_tools downloads and extracts adb.exe only if missing."""
    zip_bytes = _build_platform_tools_zip_bytes()
    resp = MagicMock()
    resp.headers = {"Content-Length": str(len(zip_bytes))}
    resp.iter_content.return_value = iter([zip_bytes])
    resp.__enter__ = MagicMock(return_value=resp)
    resp.__exit__ = MagicMock(return_value=False)

    session = MagicMock()
    session.get.return_value = resp

    logger = DualLogger(log_file=tmp_path / "adb.log")
    tools_dir = tmp_path / "tools"
    downloads_dir = tmp_path / "downloads"

    adb_path = ensure_platform_tools(
        logger, tools_dir=tools_dir, downloads_dir=downloads_dir, session=session
    )
    assert adb_path.is_file()
    assert session.get.call_count == 1

    # Second call reuses existing adb.exe without downloading again
    adb_path_2 = ensure_platform_tools(
        logger, tools_dir=tools_dir, downloads_dir=downloads_dir, session=session
    )
    logger.close()
    assert adb_path_2 == adb_path
    assert session.get.call_count == 1


def test_connect_wsa_retries_until_device_ready(tmp_path: Path) -> None:
    """connect_wsa retries connection until WSA responds in 'device' state."""
    adb = tmp_path / "adb.exe"
    adb.write_bytes(b"stub")
    logger = DualLogger(log_file=tmp_path / "adb_conn.log")

    runner = MagicMock()
    runner.run.side_effect = [
        CommandResult(command=["tasklist"], returncode=0, stdout="WsaClient.exe 1234", stderr=""),
        CommandResult(command=["adb"], returncode=1, stdout="cannot connect", stderr=""),
        CommandResult(
            command=["adb"],
            returncode=0,
            stdout="connected to 127.0.0.1:58526",
            stderr="",
        ),
        CommandResult(command=["adb"], returncode=0, stdout="device\n", stderr=""),
    ]

    connect_wsa(adb, runner, logger, max_attempts=3, retry_delay=0.01)
    logger.close()
    assert runner.run.call_count == 4


def test_install_apk_detects_adb_failure_output(tmp_path: Path) -> None:
    """install_apk raises AdbError when ADB prints Failure even on exit 0."""
    adb = tmp_path / "adb.exe"
    adb.write_bytes(b"stub")
    apk = tmp_path / "app.apk"
    apk.write_bytes(b"apk")
    logger = DualLogger(log_file=tmp_path / "adb_inst.log")

    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["adb"],
        returncode=0,
        stdout="Performing Streamed Install\nFailure [INSTALL_FAILED_INVALID_APK]",
        stderr="",
    )

    with pytest.raises(AdbError):
        install_apk(adb, apk, runner, logger)
    logger.close()


def test_ensure_wsa_running_launches_wsaclient_when_stopped(
    monkeypatch, tmp_path: Path
) -> None:
    """ensure_wsa_running launches WsaClient.exe if not already running."""
    wsa_dir = tmp_path / "WSA"
    client_dir = wsa_dir / "WsaClient"
    client_dir.mkdir(parents=True)
    wsa_client = client_dir / "WsaClient.exe"
    wsa_client.write_bytes(b"stub")

    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["tasklist"],
        returncode=0,
        stdout="INFO: No tasks are running which match the specified criteria.",
        stderr="",
    )

    popen_calls: list[list[str]] = []
    monkeypatch.setattr(
        "tinae.core.adb_manager.subprocess.Popen",
        lambda cmd, **_kwargs: popen_calls.append(cmd),
    )

    logger = DualLogger(log_file=tmp_path / "wsa_launch.log")
    launched = ensure_wsa_running(runner, logger, wsa_dir=wsa_dir)
    logger.close()

    assert launched is True
    assert popen_calls == [[str(wsa_client)]]


def test_install_xapk_pushes_obb_and_runs_install_multiple(tmp_path: Path) -> None:
    """install_apk handles .xapk bundles by pushing OBBs and running install-multiple."""
    adb = tmp_path / "adb.exe"
    adb.write_bytes(b"stub")
    xapk = tmp_path / "game.xapk"
    with zipfile.ZipFile(xapk, "w") as zf:
        zf.writestr("base.apk", b"base")
        zf.writestr("config.x86_64.apk", b"split")
        zf.writestr("Android/obb/com.example.game/main.1.com.example.game.obb", b"obb")

    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["adb"], returncode=0, stdout="Success", stderr=""
    )

    logger = DualLogger(log_file=tmp_path / "xapk.log")
    install_apk(adb, xapk, runner, logger)
    logger.close()

    cmds = [call.args[0] for call in runner.run.call_args_list]
    assert len(cmds) == 2
    assert cmds[0][3] == "push"
    assert cmds[0][4].endswith("com.example.game")
    assert cmds[0][5] == "/sdcard/Android/obb/"
    assert cmds[1][3] == "install-multiple"
    assert any(arg.endswith("base.apk") for arg in cmds[1])
    assert any(arg.endswith("config.x86_64.apk") for arg in cmds[1])
