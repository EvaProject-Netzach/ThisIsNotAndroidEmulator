"""Unit tests for core.resume_manager passive state persistence and reboot."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tinae.core.logger import DualLogger
from tinae.core.models import InstallConfig, TargetPlatform
from tinae.core.resume_manager import (
    REBOOT_REASON,
    ResumeManagerError,
    consume_resume_state,
    has_resume_state,
    load_resume_state,
    save_resume_state,
    trigger_system_reboot,
)
from tinae.core.runner import CommandExecutionError, CommandResult


def test_save_load_and_consume_resume_state_roundtrip(tmp_path: Path) -> None:
    """InstallConfig serializes passively to JSON and clears on consume."""
    state_file = tmp_path / "resume_state.json"
    apk = tmp_path / "custom.apk"
    config = InstallConfig(
        target=TargetPlatform.WIN10_ARM64,
        include_gapps=False,
        associate_apk_files=False,
        install_fdroid=True,
        install_aurora=True,
        custom_apk_paths=[apk],
        work_dir=tmp_path,
    )

    assert has_resume_state(state_path=state_file) is False
    save_resume_state(config, state_path=state_file)
    assert has_resume_state(state_path=state_file) is True
    assert load_resume_state(state_path=state_file) == config

    consumed = consume_resume_state(state_path=state_file)
    assert consumed == config
    assert has_resume_state(state_path=state_file) is False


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
