"""Archive extraction (.7z via 7zr.exe and .zip via zipfile) with live logging."""

from __future__ import annotations

import os
import shutil
import threading
import zipfile
from pathlib import Path
from typing import Callable, Optional

import requests

from .downloader import download_file
from .logger import DualLogger
from .paths import get_tools_dir, resource_path
from .runner import CommandExecutionError, CommandRunner

SEVEN_ZIP_URL = "https://www.7-zip.org/a/7zr.exe"


class ExtractionError(RuntimeError):
    """Raised when archive extraction fails or an archive format is unsupported."""


class ExtractionCancelledError(ExtractionError):
    """Raised when extraction is cancelled via a threading.Event."""


def resolve_7zr_executable(
    explicit_path: Optional[Path] = None,
    *,
    tools_dir: Optional[Path] = None,
) -> Optional[Path]:
    """Locate ``7zr.exe`` in explicit path, bundled resources, tools dir, or PATH."""
    if explicit_path is not None and explicit_path.is_file():
        return explicit_path

    for candidate in (resource_path("tools/7zr.exe"), resource_path("7zr.exe")):
        if candidate.is_file():
            return candidate

    target_tools_dir = tools_dir if tools_dir is not None else get_tools_dir()
    tools_candidate = target_tools_dir / "7zr.exe"
    if tools_candidate.is_file():
        return tools_candidate

    for binary_name in ("7zr", "7z"):
        found = shutil.which(binary_name)
        if found:
            return Path(found)

    return None


def ensure_7zr_executable(
    logger: DualLogger,
    *,
    explicit_path: Optional[Path] = None,
    tools_dir: Optional[Path] = None,
    session: Optional[requests.Session] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """Return path to ``7zr.exe``, downloading it on demand if missing."""
    existing = resolve_7zr_executable(explicit_path, tools_dir=tools_dir)
    if existing is not None:
        return existing

    target_tools_dir = tools_dir if tools_dir is not None else get_tools_dir()
    dest_path = target_tools_dir / "7zr.exe"
    logger.info(
        "7zr.exe not found locally; downloading from 7-zip.org...",
        source="extractor",
    )
    try:
        download_file(
            SEVEN_ZIP_URL,
            dest_path,
            logger,
            session=session,
            cancel_event=cancel_event,
            source="extractor",
        )
    except Exception as exc:
        raise ExtractionError(
            f"Could not locate or download 7zr.exe: {exc}"
        ) from exc

    if not dest_path.is_file():
        raise ExtractionError("7zr.exe download completed, but binary is missing.")
    return dest_path


def extract_7z(
    archive_path: Path,
    dest_dir: Path,
    logger: DualLogger,
    *,
    runner: Optional[CommandRunner] = None,
    seven_zip_path: Optional[Path] = None,
    tools_dir: Optional[Path] = None,
    session: Optional[requests.Session] = None,
    cancel_event: Optional[threading.Event] = None,
    on_line: Optional[Callable[[str], None]] = None,
) -> Path:
    """Extract a ``.7z`` archive using ``7zr.exe`` with live output streaming."""
    if not archive_path.is_file():
        raise ExtractionError(f"Archive not found: {archive_path}")

    exe = ensure_7zr_executable(
        logger,
        explicit_path=seven_zip_path,
        tools_dir=tools_dir,
        session=session,
        cancel_event=cancel_event,
    )
    dest_dir.mkdir(parents=True, exist_ok=True)
    cmd_runner = runner or CommandRunner(logger)

    logger.info(
        f"Extracting {archive_path.name} to {dest_dir}...",
        source="extractor",
    )
    try:
        cmd_runner.run(
            [str(exe), "x", str(archive_path), f"-o{dest_dir}", "-y", "-bsp1"],
            source="extractor",
            check=True,
            on_line=on_line,
        )
    except CommandExecutionError as exc:
        raise ExtractionError(
            f"7zr extraction failed for {archive_path.name}: {exc}"
        ) from exc

    logger.info(f"Extracted {archive_path.name} successfully.", source="extractor")
    return dest_dir


def extract_zip(
    archive_path: Path,
    dest_dir: Path,
    logger: DualLogger,
    *,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """Extract a ``.zip`` archive using Python's ``zipfile`` with live logging."""
    if not archive_path.is_file():
        raise ExtractionError(f"Archive not found: {archive_path}")

    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_root = dest_dir.resolve()
    logger.info(
        f"Extracting {archive_path.name} to {dest_dir}...",
        source="extractor",
    )

    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            members = zf.infolist()
            for member in members:
                if cancel_event is not None and cancel_event.is_set():
                    raise ExtractionCancelledError("Extraction cancelled by user.")

                target_path = (dest_root / member.filename).resolve()
                if not str(target_path).startswith(str(dest_root)):
                    raise ExtractionError(
                        f"Unsafe zip entry path detected: {member.filename}"
                    )

                if not member.is_dir() and target_path.exists():
                    try:
                        os.chmod(target_path, 0o777)
                    except OSError:
                        pass

                zf.extract(member, dest_root)
                if not member.is_dir():
                    logger.output(f"Extracting: {member.filename}", source="extractor")
    except ExtractionCancelledError:
        raise
    except (zipfile.BadZipFile, OSError, ExtractionError) as exc:
        if isinstance(exc, ExtractionError):
            raise
        raise ExtractionError(
            f"ZIP extraction failed for {archive_path.name}: {exc}"
        ) from exc

    logger.info(f"Extracted {archive_path.name} successfully.", source="extractor")
    return dest_dir


def extract_archive(
    archive_path: Path,
    dest_dir: Path,
    logger: DualLogger,
    *,
    runner: Optional[CommandRunner] = None,
    seven_zip_path: Optional[Path] = None,
    tools_dir: Optional[Path] = None,
    session: Optional[requests.Session] = None,
    cancel_event: Optional[threading.Event] = None,
    on_line: Optional[Callable[[str], None]] = None,
) -> Path:
    """Extract a ``.7z`` or ``.zip`` archive into ``dest_dir``."""
    suffix = archive_path.suffix.lower()
    if suffix == ".7z":
        return extract_7z(
            archive_path,
            dest_dir,
            logger,
            runner=runner,
            seven_zip_path=seven_zip_path,
            tools_dir=tools_dir,
            session=session,
            cancel_event=cancel_event,
            on_line=on_line,
        )
    if suffix == ".zip":
        return extract_zip(
            archive_path,
            dest_dir,
            logger,
            cancel_event=cancel_event,
        )
    raise ExtractionError(f"Unsupported archive format: {archive_path.suffix}")
