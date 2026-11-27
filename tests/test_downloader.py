"""Unit tests for core.downloader streaming, retries, size checks, and cancellation."""

from __future__ import annotations

import threading
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from tinae.core.downloader import (
    DownloadCancelledError,
    DownloadError,
    DownloadProgress,
    download_file,
)
from tinae.core.logger import DualLogger


def _make_stream_response(chunks: list[bytes], content_length: int | None = None):
    """Build a mock streaming requests.Response context manager."""
    resp = MagicMock()
    resp.headers = (
        {"Content-Length": str(content_length)} if content_length is not None else {}
    )
    resp.iter_content.return_value = iter(chunks)
    resp.__enter__ = MagicMock(return_value=resp)
    resp.__exit__ = MagicMock(return_value=False)
    return resp


def test_download_file_streams_with_progress_and_retries(tmp_path: Path) -> None:
    """download_file retries transient failures, verifies size, and reports progress."""
    logger = DualLogger(log_file=tmp_path / "dl.log")
    dest = tmp_path / "archive.7z"
    payload = b"hello-wsa-payload"

    session = MagicMock()
    session.get.side_effect = [
        requests.ConnectionError("temporary drop"),
        _make_stream_response([b"hello-", b"wsa-payload"], content_length=len(payload)),
    ]

    progress_events: list[DownloadProgress] = []
    result = download_file(
        "https://example.invalid/archive.7z",
        dest,
        logger,
        expected_size=len(payload),
        max_retries=2,
        retry_delay=0.01,
        session=session,
        on_progress=progress_events.append,
    )
    logger.close()

    assert result == dest
    assert dest.read_bytes() == payload
    assert not dest.with_suffix(".7z.part").exists()
    assert len(progress_events) == 2
    assert progress_events[-1].bytes_downloaded == len(payload)
    assert progress_events[-1].percent == 100.0


def test_download_file_size_mismatch_raises(tmp_path: Path) -> None:
    """download_file fails when actual downloaded size != expected_size."""
    logger = DualLogger(log_file=tmp_path / "dl_bad_size.log")
    dest = tmp_path / "bad.7z"

    session = MagicMock()
    session.get.return_value = _make_stream_response([b"short"], content_length=100)

    with pytest.raises(DownloadError):
        download_file(
            "https://example.invalid/bad.7z",
            dest,
            logger,
            expected_size=100,
            max_retries=1,
            session=session,
        )
    logger.close()
    assert not dest.exists()


def test_download_file_uses_cache_and_supports_cancel(tmp_path: Path) -> None:
    """download_file reuses valid cached files and aborts cleanly on cancel."""
    logger = DualLogger(log_file=tmp_path / "dl_cache.log")
    cached = tmp_path / "cached.7z"
    cached.write_bytes(b"12345")

    session = MagicMock()
    res = download_file(
        "https://example.invalid/cached.7z",
        cached,
        logger,
        expected_size=5,
        session=session,
    )
    assert res == cached
    session.get.assert_not_called()

    cancel_event = threading.Event()
    cancel_event.set()
    with pytest.raises(DownloadCancelledError):
        download_file(
            "https://example.invalid/other.7z",
            tmp_path / "other.7z",
            logger,
            cancel_event=cancel_event,
            session=session,
        )
    logger.close()
