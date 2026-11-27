"""On-demand Google Android Platform Tools setup and WSA ADB operations."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Optional

import requests

from .downloader import ProgressCallback, download_file
from .extractor import extract_zip
from .logger import DualLogger
from .paths import get_downloads_dir, get_tools_dir
from .runner import CommandExecutionError, CommandRunner

PLATFORM_TOOLS_URL = (
    "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
)
DEFAULT_WSA_ADB_ADDRESS = "127.0.0.1:58526"


class AdbError(RuntimeError):
    """Raised when Platform Tools setup, ADB connection, or APK install fails."""


def ensure_platform_tools(
    logger: DualLogger,
    *,
    tools_dir: Optional[Path] = None,
    downloads_dir: Optional[Path] = None,
    session: Optional[requests.Session] = None,
    cancel_event: Optional[threading.Event] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> Path:
    """Ensure official Google ``adb.exe`` is available under ``tools/platform-tools``.

    Downloads and extracts ``platform-tools-latest-windows.zip`` only when
    ``adb.exe`` is not already present locally.
    """
    target_tools_dir = tools_dir if tools_dir is not None else get_tools_dir()
    adb_exe = target_tools_dir / "platform-tools" / "adb.exe"
    if adb_exe.is_file():
        logger.info(f"Using existing ADB binary at {adb_exe}.", source="adb_manager")
        return adb_exe

    dl_dir = downloads_dir if downloads_dir is not None else get_downloads_dir()
    zip_path = dl_dir / "platform-tools-latest-windows.zip"

    logger.info("Downloading official Google Android Platform Tools...", source="adb_manager")
    download_file(
        PLATFORM_TOOLS_URL,
        zip_path,
        logger,
        session=session,
        cancel_event=cancel_event,
        on_progress=on_progress,
        source="adb_manager",
    )
    extract_zip(zip_path, target_tools_dir, logger, cancel_event=cancel_event)

    if not adb_exe.is_file():
        raise AdbError(
            f"Platform Tools extracted, but adb.exe was not found at {adb_exe}."
        )

    logger.info(f"Android Platform Tools ready at {adb_exe}.", source="adb_manager")
    return adb_exe


def connect_wsa(
    adb_path: Path,
    runner: CommandRunner,
    logger: DualLogger,
    *,
    address: str = DEFAULT_WSA_ADB_ADDRESS,
    max_attempts: int = 12,
    retry_delay: float = 5.0,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    """Connect ADB to the running WSA instance with boot-time retries."""
    attempts = max(1, max_attempts)
    logger.info(
        f"Connecting ADB to WSA at {address} (up to {attempts} attempts)...",
        source="adb_manager",
    )

    for attempt in range(1, attempts + 1):
        if cancel_event is not None and cancel_event.is_set():
            raise AdbError("ADB connection cancelled by user.")

        try:
            result = runner.run(
                [str(adb_path), "connect", address],
                timeout=15.0,
                source="adb_manager",
            )
            output_lower = result.stdout.lower()
            if result.succeeded and (
                "connected to" in output_lower or "already connected" in output_lower
            ):
                state_res = runner.run(
                    [str(adb_path), "-s", address, "get-state"],
                    timeout=10.0,
                    source="adb_manager",
                )
                if state_res.succeeded and "device" in state_res.stdout.lower():
                    logger.info(f"ADB connected to WSA ({address}).", source="adb_manager")
                    return
        except CommandExecutionError as exc:
            logger.warning(
                f"ADB connect attempt {attempt}/{attempts} error: {exc}",
                source="adb_manager",
            )

        if attempt < attempts:
            logger.info(
                f"WSA not ready yet (attempt {attempt}/{attempts}); waiting {retry_delay}s...",
                source="adb_manager",
            )
            if cancel_event is not None:
                if cancel_event.wait(retry_delay):
                    raise AdbError("ADB connection cancelled by user.")
            else:
                time.sleep(retry_delay)

    raise AdbError(
        f"Failed to connect ADB to WSA at {address} after {attempts} attempts."
    )


def install_apk(
    adb_path: Path,
    apk_path: Path,
    runner: CommandRunner,
    logger: DualLogger,
    *,
    address: str = DEFAULT_WSA_ADB_ADDRESS,
) -> None:
    """Install a single ``.apk`` file into WSA via ADB."""
    if not apk_path.is_file():
        raise AdbError(f"APK file not found: {apk_path}")

    logger.info(f"Installing APK via ADB: {apk_path.name}...", source="adb_manager")
    try:
        result = runner.run(
            [str(adb_path), "-s", address, "install", "-r", str(apk_path)],
            timeout=120.0,
            source="adb_manager",
            check=True,
        )
    except CommandExecutionError as exc:
        raise AdbError(f"ADB failed installing {apk_path.name}: {exc}") from exc

    if "failure" in result.stdout.lower():
        raise AdbError(
            f"ADB reported installation failure for {apk_path.name}: {result.stdout.strip()}"
        )

    logger.info(f"Installed {apk_path.name} successfully.", source="adb_manager")
