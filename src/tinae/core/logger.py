"""Thread-safe dual logger writing to disk and live GUI subscribers."""

from __future__ import annotations

import queue
import threading
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from .models import LogLevel, LogRecord
from .paths import get_logs_dir

LogSubscriber = Callable[[LogRecord], None]


class DualLogger:
    """Streams log records simultaneously to a UTF-8 log file and subscribers."""

    def __init__(self, log_file: Optional[Path] = None) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[LogSubscriber] = []
        self._queues: list[queue.Queue[LogRecord]] = []

        if log_file is None:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            log_file = get_logs_dir() / f"tinae_{stamp}.log"

        self.log_file = log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self._file_handle = open(self.log_file, "a", encoding="utf-8", buffering=1)

    def subscribe(self, callback: LogSubscriber) -> None:
        """Register a callback invoked synchronously on each emitted record."""
        with self._lock:
            if callback not in self._subscribers:
                self._subscribers.append(callback)

    def unsubscribe(self, callback: LogSubscriber) -> None:
        """Remove a previously registered callback."""
        with self._lock:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

    def attach_queue(self, target_queue: queue.Queue[LogRecord]) -> None:
        """Attach a thread-safe queue to receive every emitted LogRecord."""
        with self._lock:
            if target_queue not in self._queues:
                self._queues.append(target_queue)

    def detach_queue(self, target_queue: queue.Queue[LogRecord]) -> None:
        """Detach a previously attached queue."""
        with self._lock:
            if target_queue in self._queues:
                self._queues.remove(target_queue)

    def log(
        self,
        level: LogLevel,
        message: str,
        source: str = "core",
    ) -> LogRecord:
        """Create, persist, and broadcast a LogRecord."""
        record = LogRecord(
            timestamp=datetime.now(),
            level=level,
            message=message.rstrip("\r\n"),
            source=source,
        )
        formatted = record.format_line()

        with self._lock:
            if not self._file_handle.closed:
                self._file_handle.write(formatted + "\n")
                self._file_handle.flush()
            subscribers = list(self._subscribers)
            queues = list(self._queues)

        for target_queue in queues:
            target_queue.put_nowait(record)

        for callback in subscribers:
            callback(record)

        return record

    def debug(self, message: str, source: str = "core") -> LogRecord:
        """Log a debug message."""
        return self.log(LogLevel.DEBUG, message, source=source)

    def info(self, message: str, source: str = "core") -> LogRecord:
        """Log an informational message."""
        return self.log(LogLevel.INFO, message, source=source)

    def warning(self, message: str, source: str = "core") -> LogRecord:
        """Log a warning message."""
        return self.log(LogLevel.WARNING, message, source=source)

    def error(self, message: str, source: str = "core") -> LogRecord:
        """Log an error message."""
        return self.log(LogLevel.ERROR, message, source=source)

    def command(self, cmd_display: str, source: str = "runner") -> LogRecord:
        """Log an external command right before execution."""
        return self.log(LogLevel.COMMAND, f"$ {cmd_display}", source=source)

    def output(self, line: str, source: str = "runner") -> LogRecord:
        """Log a live stdout/stderr line from an external command."""
        return self.log(LogLevel.OUTPUT, line, source=source)

    def close(self) -> None:
        """Flush and close the underlying log file."""
        with self._lock:
            if not self._file_handle.closed:
                self._file_handle.flush()
                self._file_handle.close()
