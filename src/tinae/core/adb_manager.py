"""On-demand Google Android Platform Tools setup and WSA ADB operations."""

from __future__ import annotations

import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

import requests

from .downloader import ProgressCallback, download_file
from .extractor import ExtractionError, extract_zip
from .logger import DualLogger
from .paths import get_app_data_dir, get_downloads_dir, get_tools_dir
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


def is_wsa_running(runner: CommandRunner) -> bool:
    """Return True if ``WsaClient.exe`` is currently running."""
    try:
        res = runner.run(
            ["tasklist", "/FI", "IMAGENAME eq WsaClient.exe", "/NH"],
            timeout=10.0,
            source="adb_manager",
        )
        return res.succeeded and "wsaclient.exe" in res.stdout.lower()
    except CommandExecutionError:
        return False


def _find_wsa_client_exe(wsa_dir: Optional[Path] = None) -> Optional[Path]:
    """Locate ``WsaClient.exe`` inside the staged WSA directory if present."""
    search_root = wsa_dir if wsa_dir is not None else (get_app_data_dir() / "WSA")
    for candidate in (
        search_root / "WsaClient" / "WsaClient.exe",
        search_root / "WsaClient.exe",
    ):
        if candidate.is_file():
            return candidate
    return None


def ensure_wsa_running(
    runner: CommandRunner,
    logger: DualLogger,
    *,
    wsa_dir: Optional[Path] = None,
) -> bool:
    """Launch ``WsaClient.exe`` if not already running so ADB can connect."""
    if is_wsa_running(runner):
        logger.info("WsaClient.exe is already running.", source="adb_manager")
        return True

    wsa_client = _find_wsa_client_exe(wsa_dir)
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
        subprocess, "DETACHED_PROCESS", 0
    )

    if wsa_client is not None:
        logger.info(
            f"Launching WsaClient.exe from {wsa_client} to start Android subsystem...",
            source="adb_manager",
        )
        try:
            subprocess.Popen(
                [str(wsa_client)],
                cwd=str(wsa_client.parent),
                creationflags=creationflags,
            )
            return True
        except OSError as exc:
            logger.warning(
                f"Failed to launch WsaClient.exe directly: {exc}",
                source="adb_manager",
            )

    logger.info("Attempting to launch WSA via wsa:// URI...", source="adb_manager")
    try:
        if hasattr(os, "startfile"):
            os.startfile("wsa://")  # type: ignore[attr-defined]
            return True
    except OSError as exc:
        logger.warning(
            f"Could not launch WSA automatically: {exc}",
            source="adb_manager",
        )
    return False


def connect_wsa(
    adb_path: Path,
    runner: CommandRunner,
    logger: DualLogger,
    *,
    address: str = DEFAULT_WSA_ADB_ADDRESS,
    max_attempts: int = 12,
    retry_delay: float = 5.0,
    cancel_event: Optional[threading.Event] = None,
    launch_wsa: bool = True,
    wsa_dir: Optional[Path] = None,
) -> None:
    """Launch WSA if needed and connect ADB with boot-time retries."""
    if launch_wsa:
        ensure_wsa_running(runner, logger, wsa_dir=wsa_dir)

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
    """Install a ``.apk`` or ``.xapk`` bundle into WSA via ADB."""
    if not apk_path.is_file():
        raise AdbError(f"APK file not found: {apk_path}")

    if apk_path.suffix.lower() == ".xapk":
        install_xapk(adb_path, apk_path, runner, logger, address=address)
        return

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


def install_xapk(
    adb_path: Path,
    xapk_path: Path,
    runner: CommandRunner,
    logger: DualLogger,
    *,
    address: str = DEFAULT_WSA_ADB_ADDRESS,
) -> None:
    """Extract an ``.xapk`` archive, push any OBB data, and run ``install-multiple``."""
    logger.info(f"Installing XAPK bundle via ADB: {xapk_path.name}...", source="adb_manager")

    with tempfile.TemporaryDirectory(prefix="tinae_xapk_") as tmp_dir_str:
        temp_dir = Path(tmp_dir_str)
        try:
            extract_zip(xapk_path, temp_dir, logger)
        except ExtractionError as exc:
            raise AdbError(f"Failed to extract XAPK {xapk_path.name}: {exc}") from exc

        obb_root = temp_dir / "Android" / "obb"
        if obb_root.is_dir():
            for pkg_obb_dir in sorted(obb_root.iterdir()):
                if pkg_obb_dir.is_dir():
                    logger.info(
                        f"Pushing OBB data for {pkg_obb_dir.name}...",
                        source="adb_manager",
                    )
                    try:
                        runner.run(
                            [
                                str(adb_path),
                                "-s",
                                address,
                                "push",
                                str(pkg_obb_dir),
                                "/sdcard/Android/obb/",
                            ],
                            timeout=180.0,
                            source="adb_manager",
                            check=True,
                        )
                    except CommandExecutionError as exc:
                        raise AdbError(
                            f"ADB failed pushing OBB {pkg_obb_dir.name}: {exc}"
                        ) from exc

        apk_files = sorted(temp_dir.rglob("*.apk"))
        if not apk_files:
            raise AdbError(f"No .apk files found inside XAPK bundle: {xapk_path.name}")

        logger.info(
            f"Installing {len(apk_files)} APK(s) from {xapk_path.name} via install-multiple...",
            source="adb_manager",
        )
        try:
            result = runner.run(
                [
                    str(adb_path),
                    "-s",
                    address,
                    "install-multiple",
                    "-r",
                    *(str(p) for p in apk_files),
                ],
                timeout=180.0,
                source="adb_manager",
                check=True,
            )
        except CommandExecutionError as exc:
            raise AdbError(
                f"ADB install-multiple failed for {xapk_path.name}: {exc}"
            ) from exc

        if "failure" in result.stdout.lower():
            raise AdbError(
                f"ADB reported installation failure for {xapk_path.name}: {result.stdout.strip()}"
            )

    logger.info(f"Installed {xapk_path.name} successfully.", source="adb_manager")
