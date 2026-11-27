"""Unit tests for core.resume_manager state persistence and Task Scheduler."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tinae.core import resume_manager
from tinae.core.logger import DualLogger
from tinae.core.models import InstallConfig, TargetPlatform
from tinae.core.resume_manager import (
    REBOOT_REASON,
    RESUME_TASK_NAME,
    ResumeManagerError,
    build_resume_command,
    consume_resume_state,
    load_resume_state,
    save_resume_state,
    schedule_auto_resume,
    trigger_system_reboot,
)
from tinae.core.runner import CommandExecutionError, CommandResult


def test_save_and_load_resume_state_roundtrip(tmp_path: Path) -> None:
    """InstallConfig serializes to JSON and deserializes identically."""
    state_file = tmp_path / "resume_state.json"
    apk = tmp_path / "custom.apk"
    config = InstallConfig(
        target=TargetPlatform.WIN10_ARM64,
        include_gapps=False,
        install_fdroid=True,
        install_aurora=True,
        custom_apk_paths=[apk],
        work_dir=tmp_path,
    )

    save_resume_state(config, state_path=state_file)
    loaded = load_resume_state(state_path=state_file)

    assert loaded == config


def test_build_resume_command_frozen_and_dev(monkeypatch) -> None:
    """build_resume_command adapts between PyInstaller exe and python -m."""
    monkeypatch.setattr(resume_manager, "is_frozen", lambda: True)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\TINAE.exe")
    assert build_resume_command() == '"C:\\Apps\\TINAE.exe" --resume'

    monkeypatch.setattr(resume_manager, "is_frozen", lambda: False)
    monkeypatch.setattr(sys, "executable", r"C:\Python\python.exe")
    assert build_resume_command() == '"C:\\Python\\python.exe" -m tinae.main --resume'


def test_schedule_and_consume_auto_resume(monkeypatch, tmp_path: Path) -> None:
    """schedule_auto_resume registers schtasks and consume_resume_state cleans up."""
    monkeypatch.setattr(resume_manager, "is_frozen", lambda: True)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\TINAE.exe")

    state_file = tmp_path / "resume_state.json"
    logger = DualLogger(log_file=tmp_path / "resume.log")
    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["schtasks"], returncode=0, stdout="SUCCESS", stderr=""
    )

    config = InstallConfig(
        target=TargetPlatform.WIN11_X64,
        include_gapps=True,
        install_fdroid=True,
    )
    schedule_auto_resume(config, runner, logger, state_path=state_file)

    assert state_file.is_file()
    create_cmd = runner.run.call_args.args[0]
    assert create_cmd[:2] == ["schtasks", "/Create"]
    assert RESUME_TASK_NAME in create_cmd
    assert "/SC" in create_cmd and "ONLOGON" in create_cmd
    assert "/RL" in create_cmd and "HIGHEST" in create_cmd

    loaded = consume_resume_state(runner, logger, state_path=state_file)
    logger.close()

    assert loaded == config
    assert not state_file.exists()
    delete_cmd = runner.run.call_args.args[0]
    assert delete_cmd == ["schtasks", "/Delete", "/TN", RESUME_TASK_NAME, "/F"]


def test_trigger_system_reboot_runs_shutdown_and_raises_on_error(
    tmp_path: Path,
) -> None:
    """trigger_system_reboot invokes shutdown /r and wraps failures."""
    logger = DualLogger(log_file=tmp_path / "reboot.log")
    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["shutdown"], returncode=0, stdout="", stderr=""
    )

    trigger_system_reboot(runner, logger, delay_seconds=5)
    assert runner.run.call_args.args[0] == [
        "shutdown",
        "/r",
        "/t",
        "5",
        "/c",
        REBOOT_REASON,
    ]

    runner.run.side_effect = CommandExecutionError("access denied")
    with pytest.raises(ResumeManagerError):
        trigger_system_reboot(runner, logger)
    logger.close()
