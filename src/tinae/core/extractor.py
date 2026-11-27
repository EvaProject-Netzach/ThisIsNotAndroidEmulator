"""Archive extraction (.7z via 7zr.exe and .zip via zipfile) with live logging."""

from __future__ import annotations

import shutil
import threading
import zipfile
from pathlib import Path
from typing import Callable, Optional

from .logger import DualLogger
from .paths import get_tools_dir, resource_path
from .runner import CommandExecutionError, CommandRunner


class ExtractionError(RuntimeError):
    """Raised when archive extraction fails or an archive format is unsupported."""


class ExtractionCancelledError(ExtractionError):
    """Raised when extraction is cancelled via a threading.Event."""


def resolve_7zr_executable(explicit_path: Optional[Path] = None) -> Path:
    """Locate ``7zr.exe`` in bundled resources, tools dir, or system PATH."""
    if explicit_path is not None and explicit_path.is_file():
        return explicit_path

    for candidate in (resource_path("tools/7zr.exe"), resource_path("7zr.exe")):
        if candidate.is_file():
            return candidate

    tools_candidate = get_tools_dir() / "7zr.exe"
    if tools_candidate.is_file():
        return tools_candidate

    for binary_name in ("7zr", "7z"):
        found = shutil.which(binary_name)
        if found:
            return Path(found)

    raise ExtractionError(
        "Could not locate 7zr.exe in bundled resources, tools directory, or PATH."
    )


def extract_7z(
    archive_path: Path,
    dest_dir: Path,
    logger: DualLogger,
    *,
    runner: Optional[CommandRunner] = None,
    seven_zip_path: Optional[Path] = None,
    on_line: Optional[Callable[[str], None]] = None,
) -> Path:
    """Extract a ``.7z`` archive using ``7zr.exe`` with live output streaming."""
    if not archive_path.is_file():
        raise ExtractionError(f"Archive not found: {archive_path}")

    exe = resolve_7zr_executable(seven_zip_path)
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
