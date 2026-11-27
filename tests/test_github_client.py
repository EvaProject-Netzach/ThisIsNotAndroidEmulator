"""Unit tests for core.github_client WSABuilds LTS release resolution."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
import requests

from tinae.core.github_client import (
    GitHubReleaseError,
    fetch_latest_lts_asset,
    select_matching_lts_asset,
)
from tinae.core.logger import DualLogger
from tinae.core.models import TargetPlatform


def _sample_releases() -> list[dict]:
    """Return realistic mocked GitHub Releases API entries."""
    return [
        {
            "tag_name": "Windows_11_2407.40000.4.0_Nightly",
            "name": "Nightly",
            "draft": False,
            "prerelease": True,
            "assets": [
                {
                    "name": "WSA_2407.40000.4.0_x64_Release-Nightly-GApps-13.0.7z",
                    "browser_download_url": "https://example.invalid/nightly.7z",
                    "size": 100,
                }
            ],
        },
        {
            "tag_name": "Windows_11_2407.40000.4.0_LTS_2",
            "name": "Windows 11 LTS 2",
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": "WSA_2407.40000.4.0_x64_Release-Nightly-NoGApps-13.0-NoAmazon.7z",
                    "browser_download_url": "https://example.invalid/w11-x64-nogapps.7z",
                    "size": 700_000_000,
                },
                {
                    "name": "WSA_2407.40000.4.0_x64_Release-Nightly-GApps-13.0-NoAmazon.7z",
                    "browser_download_url": "https://example.invalid/w11-x64-gapps.7z",
                    "size": 800_000_000,
                },
                {
                    "name": "WSA_2407.40000.4.0_ARM64_Release-Nightly-GApps-13.0-NoAmazon.7z",
                    "browser_download_url": "https://example.invalid/w11-arm64-gapps.7z",
                    "size": 810_000_000,
                },
            ],
        },
        {
            "tag_name": "Windows_10_2311.40000.5.0_LTS_2",
            "name": "Windows 10 LTS 2",
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": "WSA_2311.40000.5.0_x64_Release-Nightly-NoGApps-13.0-NoAmazon.7z",
                    "browser_download_url": "https://example.invalid/w10-x64-nogapps.7z",
                    "size": 650_000_000,
                }
            ],
        },
        {
            "tag_name": "Windows_11_2311.40000.5.0_LTS_1",
            "name": "Older Windows 11 LTS 1",
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": "WSA_2311.40000.5.0_x64_Release-Nightly-GApps-13.0.7z",
                    "browser_download_url": "https://example.invalid/w11-old.7z",
                    "size": 600_000_000,
                }
            ],
        },
    ]


def test_select_matching_lts_asset_distinguishes_gapps_and_nogapps() -> None:
    """Filter picks newest matching LTS release and separates GApps vs NoGApps."""
    releases = _sample_releases()

    gapps_asset = select_matching_lts_asset(
        releases, TargetPlatform.WIN11_X64, include_gapps=True
    )
    assert gapps_asset is not None
    assert gapps_asset.tag_name == "Windows_11_2407.40000.4.0_LTS_2"
    assert gapps_asset.download_url == "https://example.invalid/w11-x64-gapps.7z"
    assert gapps_asset.is_gapps is True

    nogapps_asset = select_matching_lts_asset(
        releases, TargetPlatform.WIN11_X64, include_gapps=False
    )
    assert nogapps_asset is not None
    assert nogapps_asset.download_url == "https://example.invalid/w11-x64-nogapps.7z"
    assert nogapps_asset.is_gapps is False

    arm64_asset = select_matching_lts_asset(
        releases, TargetPlatform.WIN11_ARM64, include_gapps=True
    )
    assert arm64_asset is not None
    assert arm64_asset.download_url == "https://example.invalid/w11-arm64-gapps.7z"

    w10_asset = select_matching_lts_asset(
        releases, TargetPlatform.WIN10_X64, include_gapps=False
    )
    assert w10_asset is not None
    assert w10_asset.tag_name == "Windows_10_2311.40000.5.0_LTS_2"


def test_fetch_latest_lts_asset_success_and_errors(tmp_path: Path) -> None:
    """fetch_latest_lts_asset handles valid responses, HTTP errors, and misses."""
    logger = DualLogger(log_file=tmp_path / "github.log")

    mock_response = MagicMock()
    mock_response.json.return_value = _sample_releases()
    mock_session = MagicMock()
    mock_session.get.return_value = mock_response

    asset = fetch_latest_lts_asset(
        TargetPlatform.WIN11_X64,
        include_gapps=True,
        logger=logger,
        session=mock_session,
    )
    assert asset.asset_name.endswith("GApps-13.0-NoAmazon.7z")

    # Missing variant on Win10 x64 (only NoGApps in sample)
    with pytest.raises(GitHubReleaseError):
        fetch_latest_lts_asset(
            TargetPlatform.WIN10_X64,
            include_gapps=True,
            logger=logger,
            session=mock_session,
        )

    # Network failure
    mock_session.get.side_effect = requests.ConnectionError("offline")
    with pytest.raises(GitHubReleaseError):
        fetch_latest_lts_asset(
            TargetPlatform.WIN11_X64,
            include_gapps=True,
            logger=logger,
            session=mock_session,
        )

    logger.close()
