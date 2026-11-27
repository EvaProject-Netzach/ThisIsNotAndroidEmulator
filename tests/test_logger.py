"""Unit tests for core.logger DualLogger."""

from __future__ import annotations

import queue
from pathlib import Path

from tinae.core.logger import DualLogger
from tinae.core.models import LogLevel, LogRecord


def test_dual_logger_writes_file_and_notifies_subscribers(tmp_path: Path) -> None:
    """DualLogger persists lines to disk and dispatches to callbacks & queues."""
    log_file = tmp_path / "session.log"
    logger = DualLogger(log_file=log_file)

    received_callbacks: list[LogRecord] = []
    live_queue: queue.Queue[LogRecord] = queue.Queue()

    logger.subscribe(received_callbacks.append)
    logger.attach_queue(live_queue)

    logger.command("dism /online /get-features", source="test")
    logger.output("Feature Name : VirtualMachinePlatform", source="test")
    logger.info("Ready", source="test")
    logger.close()

    assert len(received_callbacks) == 3
    assert received_callbacks[0].level == LogLevel.COMMAND
    assert received_callbacks[0].message == "$ dism /online /get-features"

    queued_items = [live_queue.get_nowait() for _ in range(3)]
    assert [item.level for item in queued_items] == [
        LogLevel.COMMAND,
        LogLevel.OUTPUT,
        LogLevel.INFO,
    ]

    content = log_file.read_text(encoding="utf-8")
    assert "$ dism /online /get-features" in content
    assert "Feature Name : VirtualMachinePlatform" in content
    assert "[INFO] [test] Ready" in content
