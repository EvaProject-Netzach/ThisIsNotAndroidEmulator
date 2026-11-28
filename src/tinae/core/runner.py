"""Transparent subprocess execution with real-time DualLogger streaming."""

from __future__ import annotations

import os
import shlex
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Optional, Sequence

from .logger import DualLogger

LineCallback = Callable[[str], None]


class CommandExecutionError(RuntimeError):
    """Raised when a subprocess fails to start, times out, or exits non-zero."""

    def __init__(
        self,
        message: str,
        result: Optional[CommandResult] = None,
    ) -> None:
        super().__init__(message)
        self.result = result


@dataclass(frozen=True)
class CommandResult:
    """Structured outcome of an executed subprocess."""

    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def succeeded(self) -> bool:
        """Return True if the command exited with code 0 and did not time out."""
        return self.returncode == 0 and not self.timed_out


def format_command(command: Sequence[str]) -> str:
    """Format a command argument sequence into a readable shell-like string."""
    if os.name == "nt":
        return subprocess.list2cmdline(list(command))
    return shlex.join(command)


def _stream_pipe(
    pipe,
    collector: list[str],
    logger: DualLogger,
    source: str,
    on_line: Optional[LineCallback],
) -> None:
    """Read lines from a subprocess pipe until EOF and forward them live."""
    try:
        for raw_line in iter(pipe.readline, ""):
            line = raw_line.rstrip("\r\n")
            collector.append(line)
            logger.output(line, source=source)
            if on_line is not None:
                on_line(line)
    finally:
        pipe.close()


class CommandRunner:
    """Executes external commands while streaming all output to DualLogger."""

    def __init__(self, logger: DualLogger) -> None:
        self._logger = logger

    def run(
        self,
        command: Sequence[str],
        *,
        cwd: Optional[Path | str] = None,
        env: Optional[Mapping[str, str]] = None,
        timeout: Optional[float] = None,
        source: str = "runner",
        check: bool = False,
        on_line: Optional[LineCallback] = None,
    ) -> CommandResult:
        """Execute a subprocess and stream stdout/stderr in real time.

        Args:
            command: Argument vector (e.g. ``["dism", "/Online", ...]``).
            cwd: Optional working directory for the child process.
            env: Optional environment mapping overriding ``os.environ``.
            timeout: Optional timeout in seconds.
            source: Logger source tag for emitted records.
            check: If True, raise ``CommandExecutionError`` on non-zero exit.
            on_line: Optional callback invoked for each captured output line.

        Returns:
            ``CommandResult`` containing exit code and captured output.

        Raises:
            CommandExecutionError: If the executable cannot be launched, times
                out, or returns a non-zero exit code when ``check=True``.
        """
        cmd_list = [str(part) for part in command]
        cmd_display = format_command(cmd_list)
        self._logger.command(cmd_display, source=source)

        merged_env: Optional[dict[str, str]] = None
        if env is not None:
            merged_env = dict(os.environ)
            merged_env.update(env)

        creationflags = SUBPROCESS_FLAGS = (
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if os.name == "nt"
            else 0
        )

        try:
            process = subprocess.Popen(
                cmd_list,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                cwd=str(cwd) if cwd is not None else None,
                env=merged_env,
                creationflags=creationflags,
            )
        except OSError as exc:
            msg = f"Failed to start command '{cmd_display}': {exc}"
            self._logger.error(msg, source=source)
            raise CommandExecutionError(msg) from exc

        stdout_lines: list[str] = []
        stderr_lines: list[str] = []

        stdout_thread = threading.Thread(
            target=_stream_pipe,
            args=(process.stdout, stdout_lines, self._logger, source, on_line),
            daemon=True,
        )
        stderr_thread = threading.Thread(
            target=_stream_pipe,
            args=(process.stderr, stderr_lines, self._logger, source, on_line),
            daemon=True,
        )

        stdout_thread.start()
        stderr_thread.start()

        timed_out = False
        try:
            returncode = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            self._logger.error(
                f"Command timed out after {timeout}s: {cmd_display}",
                source=source,
            )
            process.kill()
            returncode = process.wait()

        stdout_thread.join(timeout=5.0)
        stderr_thread.join(timeout=5.0)

        result = CommandResult(
            command=cmd_list,
            returncode=returncode,
            stdout="\n".join(stdout_lines),
            stderr="\n".join(stderr_lines),
            timed_out=timed_out,
        )

        if timed_out:
            raise CommandExecutionError(
                f"Command timed out after {timeout}s: {cmd_display}",
                result=result,
            )

        if check and not result.succeeded:
            msg = f"Command exited with code {returncode}: {cmd_display}"
            self._logger.error(msg, source=source)
            raise CommandExecutionError(msg, result=result)

        return result


def run_command(
    command: Sequence[str],
    logger: DualLogger,
    **kwargs,
) -> CommandResult:
    """Convenience wrapper around ``CommandRunner.run``."""
    return CommandRunner(logger).run(command, **kwargs)
