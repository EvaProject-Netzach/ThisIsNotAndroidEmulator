"""Unit tests for core.runner subprocess execution and live logging."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tinae.core.logger import DualLogger
from tinae.core.models import LogLevel, LogRecord
from tinae.core.runner import CommandExecutionError, CommandRunner, run_command


def test_runner_streams_stdout_and_stderr_live(tmp_path: Path) -> None:
    """CommandRunner logs command and live stdout/stderr lines to DualLogger."""
    logger = DualLogger(log_file=tmp_path / "runner.log")
    records: list[LogRecord] = []
    seen_lines: list[str] = []
    logger.subscribe(records.append)

    script = (
        "import sys; "
        "print('hello stdout', flush=True); "
        "print('hello stderr', file=sys.stderr, flush=True)"
    )
    runner = CommandRunner(logger)
    result = runner.run(
        [sys.executable, "-c", script],
        source="test_runner",
        on_line=seen_lines.append,
    )
    logger.close()

    assert result.succeeded is True
    assert result.returncode == 0
    assert "hello stdout" in result.stdout
    assert "hello stderr" in result.stderr
    assert set(seen_lines) == {"hello stdout", "hello stderr"}

    assert records[0].level == LogLevel.COMMAND
    output_messages = {r.message for r in records if r.level == LogLevel.OUTPUT}
    assert output_messages == {"hello stdout", "hello stderr"}


def test_runner_check_raises_on_nonzero_exit(tmp_path: Path) -> None:
    """CommandRunner raises CommandExecutionError when check=True and exit != 0."""
    logger = DualLogger(log_file=tmp_path / "runner_fail.log")
    result = run_command(
        [sys.executable, "-c", "import sys; sys.exit(2)"],
        logger=logger,
        check=False,
    )
    assert result.succeeded is False
    assert result.returncode == 2

    with pytest.raises(CommandExecutionError) as exc_info:
        run_command(
            [sys.executable, "-c", "import sys; sys.exit(3)"],
            logger=logger,
            check=True,
        )
    logger.close()

    assert exc_info.value.result is not None
    assert exc_info.value.result.returncode == 3


def test_runner_missing_executable_raises(tmp_path: Path) -> None:
    """CommandRunner logs an error and raises CommandExecutionError on OSError."""
    logger = DualLogger(log_file=tmp_path / "runner_missing.log")
    records: list[LogRecord] = []
    logger.subscribe(records.append)

    with pytest.raises(CommandExecutionError):
        CommandRunner(logger).run(["nonexistent_binary_xyz_12345"])
    logger.close()

    assert any(r.level == LogLevel.ERROR for r in records)


def test_runner_timeout_kills_process_and_raises(
    monkeypatch, tmp_path: Path
) -> None:
    """CommandRunner kills a timed-out process and raises CommandExecutionError."""
    logger = DualLogger(log_file=tmp_path / "runner_timeout.log")

    fake_proc = MagicMock()
    fake_proc.stdout = MagicMock()
    fake_proc.stdout.readline.return_value = ""
    fake_proc.stderr = MagicMock()
    fake_proc.stderr.readline.return_value = ""
    fake_proc.wait.side_effect = [
        subprocess.TimeoutExpired(cmd=["slow"], timeout=0.1),
        -9,
    ]
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: fake_proc)

    with pytest.raises(CommandExecutionError) as exc_info:
        CommandRunner(logger).run(["slow"], timeout=0.1)
    logger.close()

    fake_proc.kill.assert_called_once()
    assert exc_info.value.result is not None
    assert exc_info.value.result.timed_out is True
    assert exc_info.value.result.succeeded is False
