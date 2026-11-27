"""Streaming file downloader with progress callbacks, retries, and size verification."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import requests

from .logger import DualLogger

CHUNK_SIZE = 65536
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 3


class DownloadError(RuntimeError):
    """Raised when a file download fails after all retries or size check fails."""


class DownloadCancelledError(DownloadError):
    """Raised when a download is cancelled via a threading.Event."""


@dataclass(frozen=True)
class DownloadProgress:
    """Live progress snapshot for an active file download."""

    bytes_downloaded: int
    total_bytes: Optional[int]
    percent: Optional[float]


ProgressCallback = Callable[[DownloadProgress], None]


def _check_cancelled(
    cancel_event: Optional[threading.Event],
    part_path: Path,
) -> None:
    """Abort the download and remove partial data if cancellation was requested."""
    if cancel_event is not None and cancel_event.is_set():
        part_path.unlink(missing_ok=True)
        raise DownloadCancelledError("Download cancelled by user.")


def _compute_percent(
    downloaded: int,
    total: Optional[int],
) -> Optional[float]:
    """Compute download completion percentage in [0.0, 100.0]."""
    if total is None or total <= 0:
        return None
    return round(min(100.0, (downloaded / total) * 100.0), 2)


def download_file(
    url: str,
    dest_path: Path,
    logger: DualLogger,
    *,
    expected_size: Optional[int] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    retry_delay: float = 1.0,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    overwrite: bool = False,
    session: Optional[requests.Session] = None,
    cancel_event: Optional[threading.Event] = None,
    on_progress: Optional[ProgressCallback] = None,
    source: str = "downloader",
) -> Path:
    """Download a file in streaming mode with retries and size verification.

    Args:
        url: Remote HTTP/HTTPS URL to download.
        dest_path: Final destination path on disk.
        logger: DualLogger instance for lifecycle logging.
        expected_size: Optional expected file size in bytes.
        max_retries: Maximum number of download attempts (>= 1).
        retry_delay: Base delay in seconds between retries (exponential backoff).
        timeout: Request timeout in seconds.
        overwrite: If False and ``dest_path`` already exists with matching
            ``expected_size``, skip downloading and return ``dest_path``.
        session: Optional ``requests.Session`` for reuse or testing.
        cancel_event: Optional event checked between chunks to cancel cleanly.
        on_progress: Optional callback receiving ``DownloadProgress`` updates.
        source: Logger source tag.

    Returns:
        Resolved destination ``Path`` once downloaded and verified.

    Raises:
        DownloadCancelledError: If ``cancel_event`` is set.
        DownloadError: If all attempts fail or the downloaded size mismatches.
    """
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest_path.with_suffix(dest_path.suffix + ".part")

    if (
        not overwrite
        and dest_path.is_file()
        and expected_size is not None
        and expected_size > 0
        and dest_path.stat().st_size == expected_size
    ):
        logger.info(
            f"Using cached download {dest_path.name} ({expected_size} bytes).",
            source=source,
        )
        if on_progress is not None:
            on_progress(
                DownloadProgress(
                    bytes_downloaded=expected_size,
                    total_bytes=expected_size,
                    percent=100.0,
                )
            )
        return dest_path

    http = session or requests.Session()
    attempts = max(1, max_retries)
    last_error: Optional[Exception] = None

    for attempt in range(1, attempts + 1):
        _check_cancelled(cancel_event, part_path)
        logger.info(
            f"Downloading {dest_path.name} (attempt {attempt}/{attempts})...",
            source=source,
        )
        try:
            with http.get(url, stream=True, timeout=timeout) as response:
                response.raise_for_status()
                header_len = response.headers.get("Content-Length")
                total_bytes: Optional[int] = expected_size
                if total_bytes is None and header_len and header_len.isdigit():
                    total_bytes = int(header_len)

                downloaded = 0
                with open(part_path, "wb") as handle:
                    for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                        _check_cancelled(cancel_event, part_path)
                        if not chunk:
                            continue
                        handle.write(chunk)
                        downloaded += len(chunk)
                        if on_progress is not None:
                            on_progress(
                                DownloadProgress(
                                    bytes_downloaded=downloaded,
                                    total_bytes=total_bytes,
                                    percent=_compute_percent(downloaded, total_bytes),
                                )
                            )

            actual_size = part_path.stat().st_size
            if expected_size is not None and expected_size > 0:
                if actual_size != expected_size:
                    raise DownloadError(
                        f"Size mismatch for {dest_path.name}: "
                        f"expected {expected_size} bytes, got {actual_size}."
                    )
            elif total_bytes is not None and total_bytes > 0:
                if actual_size != total_bytes:
                    raise DownloadError(
                        f"Incomplete download for {dest_path.name}: "
                        f"expected {total_bytes} bytes, got {actual_size}."
                    )

            os.replace(part_path, dest_path)
            logger.info(
                f"Downloaded {dest_path.name} ({actual_size} bytes).",
                source=source,
            )
            return dest_path

        except DownloadCancelledError:
            raise
        except (requests.RequestException, OSError, DownloadError) as exc:
            last_error = exc
            part_path.unlink(missing_ok=True)
            logger.warning(
                f"Download attempt {attempt}/{attempts} failed for {dest_path.name}: {exc}",
                source=source,
            )
            if attempt < attempts:
                delay = retry_delay * (2 ** (attempt - 1))
                if cancel_event is not None:
                    if cancel_event.wait(delay):
                        raise DownloadCancelledError("Download cancelled by user.")
                else:
                    time.sleep(delay)

    msg = f"Failed to download {dest_path.name} after {attempts} attempts: {last_error}"
    logger.error(msg, source=source)
    raise DownloadError(msg) from last_error
